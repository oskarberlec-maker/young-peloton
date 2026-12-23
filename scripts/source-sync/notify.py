"""A short digest of what the daily scan changed, posted only when something did.

The digest goes to the workflow step summary every run and, when the scan
added or changed races or found new review items, as a comment on one open
GitHub issue (created on first use), so GitHub notifies the repository's
watchers by e-mail. Posting needs `issues: write` in the workflow; without it
the digest is only printed. A notification problem never fails a publication.
"""
import json
import urllib.error

from season import YEAR

ISSUE_TITLE = 'Daily race reader: what changed'
SITE = 'https://www.youngpeloton.eu/race/'
MAX_LINES = 25


def _changes(history, started_at):
    return [c for c in history.get('changes', []) if c.get('at') == started_at]


def build_digest(report, history):
    """Markdown for this run, and whether it holds anything a person should see."""
    started = report.get('startedAt')
    changes = _changes(history, started)
    added = [c for c in changes if c.get('before') is None]
    states = [c for c in changes if c.get('before') is not None and set(c.get('after') or {}) == {'state'}]
    moved = [c for c in changes if c.get('before') is not None and c not in states]
    new_review = report.get('newReviewItems', [])
    approved = {name: stats.get('approvedSinceLastRun', 0)
                for name, stats in (report.get('nationalCalendars') or {}).items() if stats.get('approvedSinceLastRun')}
    breakers = [item for item in report.get('review', []) if item.get('category') == 'safety_circuit_breaker']
    lines = [f"**Daily source check {str(report.get('lastRunAt', ''))[:16].replace('T', ' ')} UTC**", '']
    if added:
        lines.append(f"New {report.get('targetYear', YEAR)} races ({len(added)}):")
        for change in added[:MAX_LINES]:
            race = change.get('after') or {}
            lines.append(f"- [{race.get('name', change.get('raceId'))}]({SITE}{change.get('raceId')}) "
                         f"{race.get('date', '')}, {race.get('countryCode', '')} ({change.get('adapter', '')})")
        if len(added) > MAX_LINES:
            lines.append(f'- … and {len(added) - MAX_LINES} more')
        lines.append('')
    if moved:
        lines.append(f'Changed dates ({len(moved)}):')
        for change in moved[:MAX_LINES]:
            before, after = change.get('before') or {}, change.get('after') or {}
            lines.append(f"- [{change.get('raceId')}]({SITE}{change.get('raceId')}): "
                         f"{before.get('date')}–{before.get('enddate')} → {after.get('date')}–{after.get('enddate')}")
        lines.append('')
    if states:
        lines.append(f'Cancelled or listed again ({len(states)}):')
        for change in states[:MAX_LINES]:
            what = 'cancelled' if change['after']['state'] == 'cancelled' else 'no longer cancelled'
            lines.append(f"- [{change.get('raceId')}]({SITE}{change.get('raceId')}): {what} ({change.get('sourceUrl')})")
        lines.append('')
    if approved:
        lines.append('Calendar entries approved since the last run: '
                     + ', '.join(f'{name} {count}' for name, count in sorted(approved.items())))
        lines.append('')
    if breakers:
        lines.append('⚠️ A safety circuit breaker stopped updates: ' + '; '.join(i.get('reason', '') for i in breakers))
        lines.append('')
    if new_review:
        lines.append(f"New review items ({report.get('newReviewItemCount', len(new_review))}):")
        for item in new_review[:MAX_LINES]:
            lines.append(f"- `{item.get('category')}` {item.get('sourceUrl')}")
        lines.append('')
    lines.append(f"Review list: {report.get('needsReview', 0)} open, {report.get('resolvedSinceLastRun', 0)} resolved since the "
                 f"last run, {len(report.get('persistentFailures', []))} failing sources retried weekly, "
                 f"{len(report.get('acknowledgedReview', []))} decided.")
    noteworthy = bool(added or moved or states or new_review or approved or breakers)
    return '\n'.join(lines) + '\n', noteworthy


def post(api, text):
    """Comment on the open digest issue, creating it if needed. Returns a status line."""
    try:
        issues = api('/issues?state=open&per_page=100&creator=github-actions%5Bbot%5D')
        issue = next((i for i in issues if i.get('title') == ISSUE_TITLE and 'pull_request' not in i), None)
        if issue is None:
            issue = api('/issues', {'title': ISSUE_TITLE, 'body': 'Comments here list what each daily source check changed. '
                                    'Close the issue to stop notifications; the next noteworthy run opens a new one.'})
        api(f"/issues/{issue['number']}/comments", {'body': text})
        return f"Digest posted to issue #{issue['number']}"
    except urllib.error.HTTPError as error:
        if error.code in (403, 404):
            return 'Digest not posted: the workflow token needs `issues: write`'
        return f'Digest not posted: HTTP {error.code}'
    except Exception as error:  # never fail a publication because of a notification
        return f'Digest not posted: {str(error)[:200]}'


if __name__ == '__main__':
    import sys
    from pathlib import Path
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else 'sync-data')
    text, noteworthy = build_digest(json.loads((folder / 'report.json').read_text(encoding='utf-8')),
                                    json.loads((folder / 'history.json').read_text(encoding='utf-8')))
    print(text)
    print('noteworthy:', noteworthy)
