"""Skip redundant scheduled scans, but never let a delayed schedule starve the scan.

GitHub runs scheduled workflows late (by 15-20 hours in December 2026), so a
"once per local day" rule could leave almost two days without a scan: a run that
finished just after midnight blocked every trigger until the next evening.
A scheduled trigger now runs when the last complete live scan is either from an
earlier local day or older than STALE_AFTER, and never within MIN_GAP of it.
"""
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo('Europe/Ljubljana')
STALE_AFTER = dt.timedelta(hours=18)
MIN_GAP = dt.timedelta(hours=6)


def should_scan(event, status, now):
    # Manual runs and code upgrades must always execute.
    if event != 'schedule' or status.get('complete') is not True or status.get('mode') != 'live':
        return True
    try:
        finished = dt.datetime.fromisoformat(status['lastRunAt'].replace('Z', '+00:00'))
        if finished.tzinfo is None or finished > now:
            return True
        age = now - finished
        if age < MIN_GAP:
            return False
        return finished.astimezone(LOCAL).date() != now.astimezone(LOCAL).date() or age >= STALE_AFTER
    except (KeyError, TypeError, ValueError, AttributeError):
        return True


def main():
    path = Path('sync-data/status.json')
    try:
        status = json.loads(path.read_text()) if path.exists() else {}
        if not isinstance(status, dict):
            status = {}
    except (ValueError, OSError):
        status = {}
    run = should_scan(os.environ.get('GITHUB_EVENT_NAME'), status, dt.datetime.now(dt.timezone.utc))
    message = ('Starting source scan.' if run else
               'Skipped redundant scheduled scan: a complete live report was published recently '
               '(same day in Europe/Ljubljana and less than 18 hours ago, or less than 6 hours ago).')
    print(message)
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            output.write('run=' + str(run).lower() + '\n')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as output:
            output.write(message + '\n')


if __name__ == '__main__':
    main()
