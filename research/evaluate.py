"""Run the hand-labelled comparison against the bundled fictional history."""

import argparse
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from asof_docs.demo import create_demo
from asof_docs.repository import Repository
from asof_docs.service import EvidenceSearch


def measure(questions, search, method, latest_only=False):
    hits = total = multi_hits = future = 0
    started = perf_counter()
    misses = []
    head = search.repo.resolve()
    for item in questions:
        covered = True
        for scope in item['scopes']:
            target = search.repo.resolve(scope.get('ref', 'HEAD'), scope.get('as_of'))
            shown = head if latest_only else target
            response = search.search(item['question'], shown, method, limit=3)
            total += 1
            time_match = response['snapshot']['sha'] == target.sha
            shown_at = datetime.fromisoformat(shown.date.replace('Z', '+00:00'))
            target_at = datetime.fromisoformat(target.date.replace('Z', '+00:00'))
            future += shown_at > target_at
            evidence_match = any(scope['path'] == hit['path'] and scope['text'].lower() in hit['text'].lower()
                                 for hit in response['results'])
            success = time_match and evidence_match
            hits += success
            covered &= success
            if not success:
                misses.append({'question': item['id'], 'expected': scope['text'], 'wrong_revision': not time_match})
        multi_hits += covered
    return {'evidence_hit_at_3': f'{hits}/{total}', 'all_scopes_hit_at_3': f'{multi_hits}/{len(questions)}',
            'future_snapshot_uses': future, 'seconds': round(perf_counter() - started, 3), 'misses': misses}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--semantic', action='store_true')
    parser.add_argument('--cache-dir', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    questions = json.loads(Path(__file__).with_name('questions.json').read_text(encoding='utf-8'))
    with TemporaryDirectory() as temp:
        search = EvidenceSearch(Repository(create_demo(Path(temp) / 'demo')),
                                ('keyword', 'semantic', 'hybrid'), args.cache_dir)
        report = {'head-only keyword': measure(questions, search, 'keyword', latest_only=True),
                  'as-of keyword': measure(questions, search, 'keyword')}
        if args.semantic:
            report['as-of semantic'] = measure(questions, search, 'semantic')
            report['as-of hybrid'] = measure(questions, search, 'hybrid')
    formatted = json.dumps(report, indent=2) + '\n'
    if args.output:
        args.output.write_text(formatted, encoding='utf-8')
    print(formatted, end='')


if __name__ == '__main__':
    main()
