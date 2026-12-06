import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .demo import create_demo
from .model import DEFAULT_CACHE, install
from .repository import RepoError, Repository
from .server import serve
from .service import EvidenceSearch


def parser():
    main = argparse.ArgumentParser(description='Search the Markdown and text documents in a Git snapshot.')
    commands = main.add_subparsers(dest='command', required=True)
    web = commands.add_parser('serve', help='Open a local browser interface')
    web.add_argument('repo', nargs='?', default='.')
    web.add_argument('--demo', action='store_true', help='Use a temporary fictional repository with three releases')
    web.add_argument('--port', type=int, default=8796)
    web.add_argument('--prefix', default='', help='Search only this repository-relative directory')
    web.add_argument('--semantic', action='store_true', help='Enable embeddings and hybrid search')
    web.add_argument('--cache-dir', type=Path, help='Directory for downloaded embedding model files')
    query = commands.add_parser('query', help='Print ranked evidence and citations as JSON')
    query.add_argument('repo')
    query.add_argument('question')
    query.add_argument('--ref', default='HEAD')
    query.add_argument('--as-of', metavar='YYYY-MM-DD')
    query.add_argument('--prefix', default='')
    query.add_argument('--method', choices=('keyword', 'semantic', 'hybrid'), default='keyword')
    query.add_argument('--cache-dir', type=Path)
    query.add_argument('--limit', type=int, default=5)
    model = commands.add_parser('model', help='Download and verify optional semantic search files')
    model.add_argument('--cache-dir', type=Path, default=DEFAULT_CACHE)
    return main


def main():
    args = parser().parse_args()
    try:
        if args.command == 'model':
            install(args.cache_dir)
            print(f'Semantic search files verified in {args.cache_dir.resolve()}')
        elif args.command == 'query':
            repo = Repository(args.repo, args.prefix)
            search = EvidenceSearch(repo, methods=(args.method,), cache_dir=args.cache_dir)
            result = search.search(args.question, repo.resolve(args.ref, args.as_of), args.method, args.limit)
            print(json.dumps(result, indent=2))
        else:
            methods = ('keyword', 'semantic', 'hybrid') if args.semantic else ('keyword',)
            if args.demo:
                with TemporaryDirectory(prefix='asof-docs-') as temp:
                    root = create_demo(Path(temp) / 'fixture')
                    serve(EvidenceSearch(Repository(root, args.prefix), methods, args.cache_dir), args.port, demo=True)
            else:
                serve(EvidenceSearch(Repository(args.repo, args.prefix), methods, args.cache_dir), args.port)
    except (RepoError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
