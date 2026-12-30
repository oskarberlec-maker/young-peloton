"""Link a published race to its earlier edition when only the wording of the name changed.

Editions are recognised by name, country and category. Organisers in France
rewrite the title every year ("Open 2/3" becomes "Open 1/2/3", a sponsor or
"8EME" is added), but the FFC keeps the event number. The link lets the website
show last year's edition and tells riders who saved it about the new date.
"""
import datetime as dt
import re

from core import normalized
from locations import RACE_WORDS
from season import in_season

FFC = 'FR-FFC-'
# Words of a French title that do not say which race it is.
COMMON = RACE_WORDS | set("""access acces avec boucle boucles championnat challenge classic classique criterium cycliste cyclistes dames departemental edition
    elite federale feminin feminine feminines femmes juniors manche memorial open regional ronde saint sainte sauf semi nocturne trophee etoile""".split())
MAX_SHIFT_DAYS = 60


def _words(name):
    return {word for word in re.findall(r'[a-z]{4,}', normalized(name)) if word not in COMMON}


def _number(race):
    return race.get('officialEventId') or (race['id'] if race['id'].startswith(FFC) else '')


def _sexes(race):
    return {'U19M': {'M'}, 'M': {'M'}, 'U19W': {'Ž'}, 'Ž': {'Ž'}}.get(race.get('sex'), {'M', 'Ž'})


def same_race(new, old):
    """Two editions with one event number: a shared category, about the same time of year and a word that names the race."""
    first, second = dt.date.fromisoformat(old['date']), dt.date.fromisoformat(new['date'])
    return (bool(_sexes(new) & _sexes(old)) and abs((second - first).days - 364 * (second.year - first.year)) <= MAX_SHIFT_DAYS
            and (normalized(new['name']) == normalized(old['name']) or bool(_words(new['name']) & _words(old['name']))))


def link_editions(confirmed, races):
    """Fill `source2026Id` of published FFC races from `races` (every known edition); returns the IDs of the linked races."""
    earlier = {}
    for race in races:
        if _number(race).startswith(FFC) and race.get('date') and not in_season(race) and not race.get('duplicate') and race.get('state') != 'merged':
            earlier.setdefault(_number(race), []).append(race)
    taken = {race.get('source2026Id') for race in confirmed.values()}
    linked = []
    for rid, race in confirmed.items():
        if race.get('source2026Id') or not _number(race).startswith(FFC):
            continue
        candidates = [old for old in earlier.get(_number(race), []) if old['id'] not in taken and same_race(race, old)]
        if len(candidates) == 1:
            race['source2026Id'] = candidates[0]['id']
            taken.add(candidates[0]['id'])
            linked.append(rid)
    return linked
