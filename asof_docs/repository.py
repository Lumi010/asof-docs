from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import quote


TEXT_EXTENSIONS = {'.md', '.mdx', '.txt', '.rst', '.adoc'}
MAX_DOCS = 400
MAX_FILE_BYTES = 256_000
MAX_SNAPSHOT_BYTES = 8_000_000


class RepoError(ValueError):
    pass


@dataclass(frozen=True)
class Snapshot:
    sha: str
    date: str
    subject: str


@dataclass(frozen=True)
class Document:
    path: str
    text: str


class Repository:
    def __init__(self, directory, prefix=''):
        self.directory = Path(directory).resolve()
        if not self.directory.is_dir():
            raise RepoError('Choose an existing Git repository directory.')
        self.directory = Path(self.git('rev-parse', '--show-toplevel').decode().strip())
        prefix = PurePosixPath(prefix.strip('/'))
        if '..' in prefix.parts or '\\' in str(prefix):
            raise RepoError('Use a repository-relative scope such as docs or docs/guides.')
        self.prefix = '' if str(prefix) == '.' else str(prefix)
        self.github = None
        try:
            remote = self.git('config', '--get', 'remote.origin.url').decode().strip()
        except RepoError:
            remote = ''
        match = re.fullmatch(r'(?:https://github\.com/|git@github\.com:)([\w.-]+/[\w.-]+?)(?:\.git)?/?', remote)
        if match:
            self.github = 'https://github.com/' + match.group(1)

    def git(self, *args, data=None):
        try:
            result = subprocess.run(
                ['git', '--no-pager', '--no-replace-objects', '-C', str(self.directory), *args],
                input=data, capture_output=True, timeout=20, check=False,
            )
        except FileNotFoundError as error:
            raise RepoError('Git is required on PATH.') from error
        except subprocess.TimeoutExpired as error:
            raise RepoError('Git took too long. Try a smaller repository or scope.') from error
        if result.returncode:
            detail = result.stderr.decode('utf-8', errors='replace').strip()
            raise RepoError(detail or 'Git could not read that revision.')
        return result.stdout

    def resolve(self, ref='HEAD', as_of=None):
        try:
            sha = self.git('rev-parse', '--verify', '--end-of-options', f'{ref}^{{commit}}').decode().strip()
        except RepoError as error:
            raise RepoError(f'Could not resolve Git ref {ref!r}.') from error
        if as_of:
            try:
                day = date.fromisoformat(as_of)
                if day.isoformat() != as_of:
                    raise ValueError
            except ValueError as error:
                raise RepoError('Use YYYY-MM-DD for an as-of date.') from error
            sha = self.git('rev-list', '-1', '--first-parent', f'--before={day.isoformat()}T23:59:59+00:00', sha).decode().strip()
            if not sha:
                raise RepoError(f'No commit on {ref!r} at or before {day.isoformat()} UTC.')
        info = self.git('show', '-s', '--format=%cI%x00%s', sha).decode('utf-8', errors='replace').rstrip('\n')
        timestamp, subject = info.split('\0', 1)
        return Snapshot(sha, timestamp, subject)

    @lru_cache(maxsize=8)
    def documents(self, sha):
        paths = (f':(literal){self.prefix}',) if self.prefix else ()
        tree = self.git('ls-tree', '-r', '-z', '-l', sha, '--', *paths)
        selected = []
        total_bytes = 0
        for entry in tree.split(b'\0'):
            if not entry:
                continue
            metadata, path = entry.split(b'\t', 1)
            mode, kind, blob, size = metadata.split()
            path = path.decode('utf-8', errors='replace')
            if mode not in {b'100644', b'100755'} or kind != b'blob':
                continue
            if PurePosixPath(path).suffix.lower() not in TEXT_EXTENSIONS or int(size) > MAX_FILE_BYTES:
                continue
            selected.append((path, blob))
            total_bytes += int(size)
        if len(selected) > MAX_DOCS or total_bytes > MAX_SNAPSHOT_BYTES:
            raise RepoError('Scope exceeds 400 documents or 8 MB. Set --prefix to narrow the search.')
        if not selected:
            return ()
        payload = self.git('cat-file', '--batch', data=b'\n'.join(blob for _, blob in selected) + b'\n')
        docs = []
        offset = 0
        for path, blob in selected:
            end = payload.index(b'\n', offset)
            object_id, kind, size = payload[offset:end].split()
            if object_id != blob or kind != b'blob':
                raise RepoError('Could not parse a documentation blob from Git.')
            limit = end + 1 + int(size)
            content = payload[end + 1:limit]
            offset = limit + 1
            if b'\0' not in content:
                docs.append(Document(path, content.decode('utf-8', errors='replace')))
        return tuple(docs)

    def source_url(self, snapshot, path, first, last):
        if not self.github:
            return None
        return f'{self.github}/blob/{snapshot.sha}/{quote(path, safe="/")}#L{first}-L{last}'
