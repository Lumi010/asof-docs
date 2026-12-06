"""A fictional service with dated policy and runbook changes for the demo."""

import os
from pathlib import Path
import subprocess


POLICIES = {
    'docs/exports.md': '''# Export storage

## Customer downloads
Generated download links expire after 48 hours. Customers can request a fresh link from Order History.

## Archived bulk exports
Bulk exports are kept for 30 days before the archive removes them. Individual orders are unaffected.
''',
    'docs/delivery.md': '''# Webhook delivery

## Retry policy
The relay retries three times after 2, 5, and 12 seconds. Once retries are exhausted, the delivery enters the failed queue.

## Signing
Verify the HMAC SHA-256 signature against the raw request body. Use the stable event ID to deduplicate retries.
''',
    'docs/support.md': '''# Support runbook

## Incident ownership
The Warehouse Ops team handles fulfillment outages. Page them using the incident channel for high severity events.

## Help with downloads
Buyers who lost an export link can regenerate it from the Order History page. Export links are separate from refunds.
''',
    'docs/data.md': '''# Data operations

## Backup schedule
The backup job runs nightly at 02:00 UTC. Operators can restore a snapshot with the recovery runbook.

## Webhook attempt logs
Attempt logs remain queryable for 14 days. Payloads are excluded from exported traces.
''',
    'docs/security.md': '''# Account access

## Recovery codes
Keep a recovery code somewhere safe. The account will accept a code once before it expires.

## Password resets
The password reset window is 15 minutes. Reset requests do not affect customer downloads.
''',
}

RELEASES = (
    ('v1', '2025-01-10', 'Document the initial service policies', {}),
    ('v2', '2025-04-15', 'Increase retry budget and update retention', {
        'docs/exports.md': [('48 hours', '24 hours'), ('30 days', '60 days')],
        'docs/delivery.md': [('three times after 2, 5, and 12 seconds', 'four times after 5, 15, 45, and 120 seconds')],
        'docs/support.md': [('Warehouse Ops', 'Platform Reliability')],
        'docs/data.md': [('02:00 UTC', '03:30 UTC'), ('14 days', '21 days')],
    }),
    ('v3', '2025-09-20', 'Shorten download windows and add customer verification', {
        'docs/exports.md': [('24 hours', '12 hours'), ('60 days', '90 days')],
        'docs/delivery.md': [('four times after 5, 15, 45, and 120 seconds', 'twice after 30 and 90 seconds')],
        'docs/support.md': [('Platform Reliability', 'Customer Operations')],
        'docs/data.md': [('03:30 UTC', '04:15 UTC'), ('21 days', '7 days')],
        'docs/security.md': [('Keep a recovery code somewhere safe. The account will accept a code once before it expires.', 'Verify access with a backup security key. The administrator approves key replacement.')],
    }),
)


def create_demo(directory):
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=False)

    def git(*args, env=None):
        subprocess.run(['git', '-C', str(root), *args], env=env, check=True, capture_output=True)

    git('init', '-q', '-b', 'main')
    git('config', 'user.name', 'As-of Docs demo')
    git('config', 'user.email', 'demo@example.invalid')
    git('config', 'core.autocrlf', 'false')
    git('config', 'commit.gpgsign', 'false')
    current = dict(POLICIES)
    (root / 'docs').mkdir()
    for tag, day, subject, edits in RELEASES:
        for path, replacements in edits.items():
            for old, new in replacements:
                assert old in current[path]
                current[path] = current[path].replace(old, new, 1)
        for path, content in current.items():
            (root / path).write_text(content, encoding='utf-8', newline='\n')
        stamp = f'{day}T12:00:00+00:00'
        git('add', '--', 'docs')
        git('commit', '-qm', subject, env={**os.environ, 'GIT_AUTHOR_DATE': stamp, 'GIT_COMMITTER_DATE': stamp})
        git('tag', tag)
    return root
