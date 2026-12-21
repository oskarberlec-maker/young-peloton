"""The season the daily reader works on. The year is written nowhere else.

From 1 November the reader looks for the next season: by then the junior road
season is over and the UCI and the federations publish their next calendars.
Races of the finished season stay published and become the "previous edition"
a new race is matched with. The website uses the same rule (src/lib/season.ts).

Stored names from the first season (`had2027Evidence`, `needs_reader_2027`,
`calendarVerified2027`, `source2026Id`, …) are kept in every season: renaming
them would break the published reports. They mean "the reader's season" and
"the previous edition".
"""
import datetime as dt
import os
import re

SWITCH_MONTH = 11
ARCHIVE_YEAR = 2026  # the frozen archive in public/data/2026
FIRST_YEAR = 2027    # the first season this reader published


def season_year(day):
    """The season a run on this day reads."""
    return max(FIRST_YEAR, day.year + (day.month >= SWITCH_MONTH))


# YP_SEASON reads another season by hand; the tests use it to stay on theirs.
YEAR = int(os.environ.get('YP_SEASON') or season_year(dt.datetime.now(dt.timezone.utc).date()))
PAST_YEARS = tuple(range(ARCHIVE_YEAR, YEAR))
CONFIRMED = f'confirmed{YEAR}'  # this season's races in overrides.json
UCI_ID = f'uci-{YEAR}-'
UCI_DETAIL = f'https://www.uci.org/competition-details/{YEAR}/ROA/'
YEAR_PATTERN = re.compile(rf'(?<!\d){YEAR}(?!\d)')


def in_season(race):
    return str(race.get('date') or '').startswith(f'{YEAR}-')


def published_editions(overlay):
    """Races of every season this reader has published, up to the current one."""
    return [race for year in range(FIRST_YEAR, YEAR + 1) for race in overlay.get(f'confirmed{year}', {}).values()]


def latest_editions(races, identity):
    """Leave out earlier editions that a later finished season replaced.

    A race known from 2026 and 2027 would otherwise count as two possible
    previous editions of its 2028 race. In the first season nothing is left out.
    """
    replaced = set()
    by_identity = {}
    for race in races:
        by_identity.setdefault(identity(race), []).append(race)
    for race in races:
        year = str(race.get('date') or '')[:4]
        if not (year.isdigit() and FIRST_YEAR <= int(year) < YEAR):
            continue
        if race.get('source2026Id'):
            replaced.add(race['source2026Id'])
        replaced.update(other['id'] for other in by_identity[identity(race)] if str(other.get('date') or '')[:4] < year)
    return [race for race in races if race['id'] not in replaced]


def carried_state(previous):
    """What stays valid from the last run. A new season starts without the old one's evidence.

    Hosts that refuse access and pages that no longer exist stay known; every
    source is read again, because "no dates found" was said about another year.
    """
    if previous.get('season', FIRST_YEAR) == YEAR:
        return previous
    return {'sources': {}, **{key: previous[key] for key in ('hostBlocks', 'hostCooldowns', 'goneSources') if key in previous}}
