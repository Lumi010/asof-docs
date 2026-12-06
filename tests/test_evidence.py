import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from asof_docs.demo import create_demo
from asof_docs.repository import Document, RepoError, Repository
from asof_docs.retrieval import KeywordIndex, fuse, passages
from asof_docs.service import EvidenceSearch


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = create_demo(Path(temp.name) / 'demo')
        self.repo = Repository(self.root)
        self.search = EvidenceSearch(self.repo)

    def test_ref_and_date_use_same_committed_data(self):
        earlier = self.repo.resolve('v1')
        date = self.repo.resolve(as_of='2025-02-01')
        self.assertEqual(earlier, date)
        self.assertEqual(self.repo.resolve(as_of='2025-04-15'), self.repo.resolve('v2'))
        old = self.search.search('customer download link expire', earlier)['results'][0]
        new = self.search.search('customer download link expire', self.repo.resolve())['results'][0]
        self.assertIn('48 hours', old['text'])
        self.assertIn('12 hours', new['text'])

    def test_working_tree_changes_are_ignored(self):
        (self.root / 'docs' / 'exports.md').write_text('Uncommitted replacement', encoding='utf-8')
        (self.root / 'docs' / 'untracked.md').write_text('Untracked document', encoding='utf-8')
        source = self.search.source(self.repo.resolve(), 'docs/exports.md')
        self.assertNotIn('Uncommitted replacement', source['lines'])
        with self.assertRaises(RepoError):
            self.search.source(self.repo.resolve(), 'docs/untracked.md')

    def test_takes_scope_and_produces_pinned_url(self):
        self.repo.git('remote', 'add', 'origin', 'https://github.com/example/repo.git')
        repo = Repository(self.root, 'docs/exports.md')
        snapshot = repo.resolve('v2')
        self.assertEqual([doc.path for doc in repo.documents(snapshot.sha)], ['docs/exports.md'])
        self.assertEqual(repo.source_url(snapshot, 'docs/sample path.md', 2, 5),
                         f'https://github.com/example/repo/blob/{snapshot.sha}/docs/sample%20path.md#L2-L5')

    def test_ref_and_date_errors_do_not_fall_back_to_head(self):
        for ref, day in [('missing', None), ('HEAD', '2025-01-01'), ('HEAD', '01-02-2025'), ('--all', None)]:
            with self.subTest(ref=ref, day=day), self.assertRaises(RepoError):
                self.repo.resolve(ref, day)

    def test_as_of_does_not_include_work_before_it_merged(self):
        self.repo.git('switch', '-c', 'next', 'v2')
        (self.root / 'docs' / 'upcoming.md').write_text('Future policy', encoding='utf-8')
        self.repo.git('add', '--', 'docs/upcoming.md')

        def dated_git(day, *args):
            stamp = f'{day}T12:00:00+00:00'
            env = {**os.environ, 'GIT_AUTHOR_DATE': stamp, 'GIT_COMMITTER_DATE': stamp}
            subprocess.run(['git', '-C', str(self.root), *args], env=env, check=True, capture_output=True)

        dated_git('2025-05-08', 'commit', '-m', 'Draft a future policy')
        self.repo.git('switch', 'main')
        dated_git('2025-10-02', 'merge', '--no-ff', 'next', '-m', 'Release the new policy')
        before_merge = self.repo.resolve('main', '2025-05-20')
        self.assertEqual(before_merge, self.repo.resolve('v2'))
        before_paths = [doc.path for doc in self.repo.documents(before_merge.sha)]
        after_paths = [doc.path for doc in self.repo.documents(self.repo.resolve().sha)]
        self.assertNotIn('docs/upcoming.md', before_paths)
        self.assertIn('docs/upcoming.md', after_paths)


class RetrievalTests(unittest.TestCase):
    def test_passages_keep_exact_document_lines(self):
        document = Document('docs/notes.md', '# One\n\nFirst paragraph\n\n## Two\nSecond paragraph\n')
        chunks = list(passages(document))
        self.assertEqual((chunks[1].heading, chunks[1].first, chunks[1].last), ('Two', 5, 6))
        self.assertEqual(chunks[1].text, '\n'.join(document.text.splitlines()[4:6]))

    def test_keyword_returns_empty_for_no_overlap_and_fuses_agreement(self):
        chunks = tuple(passages(Document('test.md', '# Export\nDownload links expire.\n## Backup\nDaily copies.')))
        index = KeywordIndex(chunks)
        self.assertEqual(index.rank('unicorn'), [])
        self.assertEqual(index.rank('download')[0], 0)
        self.assertEqual(fuse([[0, 1], [2, 1]])[0], 1)
