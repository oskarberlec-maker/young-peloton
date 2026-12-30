"""Where a race is: the approximate position of its town, for the map on the website.

The FFC's event pages have a map with the town of the race ("Les points ne
représentent pas l'endroit précis mais la ville de la compétition"). Other
calendars only name the town; its position comes from data/places.tsv.gz, a
list built by build_places.py. A name that fits several towns stays without a
position: the website then shows the race at the centre of its country.
"""
import collections
import gzip
import math
import re
from functools import lru_cache
from pathlib import Path

from core import normalized
from ffc_discovery import event_id

FILE = Path(__file__).with_name('data') / 'places.tsv.gz'
DEPARTMENTS = FILE.with_name('departments.tsv')
# kind: a town (t), a village (v), or a place of the 2026 archive: a town (k) or an area (a).
Place = collections.namedtuple('Place', 'kind name lat lon population regions')
# A French department whose name has several words ("Hautes-Alpes"; "Nord" or "Landes" mean other things too):
# the middle of its communes, and how far the farthest one is.
Department = collections.namedtuple('Department', 'name lat lon radius')
SAME_TOWN_KM = 12  # the FFC's point is the middle of a commune, not its town hall
MOVED_KM = 15
STAGE_KM = 100
NEXT_DOOR_KM = 25  # a race named after a department may start just outside it
# "S. João de Ver", "St. Pölten" and "Sankt Pölten": one word for a saint.
WORDS = {**dict.fromkeys(('s', 'st', 'saint', 'sankt', 'sint', 'san', 'sant', 'sao'), 's'),
         **dict.fromkeys(('sta', 'ste', 'santa', 'sainte'), 'sta')}
LETTERS = str.maketrans({'ø': 'o', 'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'ł': 'l', 'đ': 'd', 'ð': 'd', 'þ': 'th', 'ı': 'i', **dict.fromkeys("'’`´", ' ')})
ARTICLES = {'s', 'sta', 'la', 'le', 'les', 'l', 'd', 'de', 'du', 'des', 'sur', 'en'}
# Words of French race names that are also a commune, or begin the name of one.
RACE_WORDS = set("""anjou art basse bois bourg bretagne cap champ champs chapelle chateau circuit coeur cote courses dame dames fete fontaine
    france grand grande grands haut haute hautes hauts ligne loire marche mont montagne monts notre pays petit petite pierre plaine pont port
    prix route routes sous souvenir tour tours val vallee vallees vallons vert verte village villages ville hommes""".split())
# "TOURS - EUROPE" near the city of Tours is that city, "MONTS - Access" near Monts that town.
CITIES = {'tours', 'monts'}
# The German calendar names the regional federation, not the state.
FEDERATIONS = {'DE': {'bad': 'baden wurttemberg', 'wtb': 'baden wurttemberg'}}


def key(name):
    """One spelling of a name: accents, case, punctuation and abbreviated saints do not matter."""
    return ' '.join(WORDS.get(w, w) for w in re.sub(r'[^a-z0-9]+', ' ', normalized((name or '').lower().translate(LETTERS))).split())


def distance(a_lat, a_lon, b_lat, b_lon):
    """Kilometres, exact enough within a country."""
    return math.hypot((a_lat - b_lat) * 111.2, (a_lon - b_lon) * 111.2 * math.cos(math.radians((a_lat + b_lat) / 2)))


@lru_cache(maxsize=1)
def _rows():
    rows = collections.defaultdict(list)
    with gzip.open(FILE, 'rt', encoding='utf-8') as lines:
        for line in lines:
            rows[line[:2]].append(line.rstrip('\n').split('\t'))
    return rows


@lru_cache(maxsize=None)
def _country(country):
    """(name -> places, other spelling -> places, region name -> region codes)"""
    own, other, regions = (collections.defaultdict(list) for _ in range(3))
    for row in _rows().get(country, ()):
        if len(row) == 2:
            for name in row[1].split('|'):
                regions[name].append(row[0][3:])
            continue
        _, kind, name, lat, lon, population, region, others = row
        place = Place(kind, name, float(lat), float(lon), int(population), (region, region.split('.')[0]))
        own[key(name) if country == 'FR' else name].append(place)
        for spelling in filter(None, others.split('|')):
            other[spelling].append(place)
    return own, other, regions


def _one(places):
    """The one place meant, or None when it could be several."""
    towns = [p for p in places if p.kind in 'ka'] or [p for p in places if p.kind != 'v'] or places
    towns = sorted(towns, key=lambda p: -p.population)
    if not towns:
        return None
    first = towns[0]
    others = [p for p in towns[1:] if distance(first.lat, first.lon, p.lat, p.lon) > SAME_TOWN_KM]
    return first if not others or first.population >= max(5000, 10 * others[0].population) else None


def _named(country, name, region):
    own, other, regions = _country(country)
    words = key(name).split()
    codes = regions.get(FEDERATIONS.get(country, {}).get(region, region)) if region else None
    tries = [(words, codes)]
    if len(words) == 2:
        tries.append((words[::-1], codes))  # "Llodio Laudio"
    if len(words) > 1 and words[-1] in regions and (codes == regions[words[-1]] if codes else len(words[-1]) == 2):
        tries.append((words[:-1], regions[words[-1]]))  # "Ehrendingen AG", "Undiano (Navarra)"
    for spelled, within in tries:
        spelling = ' '.join(spelled)
        if len(spelling) < 3:
            continue
        # A region the list knows decides: Viella in Asturias is not Viella in Lleida.
        named, called = ([p for p in index.get(spelling, ()) if (p.regions[0] in ('', region) or not region if p.kind in 'ka' else
                                                                 not within or set(p.regions) & set(within))] for index in (own, other))
        found = _one(named or called)
        # The Greek calendar's Irakleio is the city on Crete, not the suburb of Athens that the list spells that way.
        larger = found and any(p.population > found.population and distance(found.lat, found.lon, p.lat, p.lon) > SAME_TOWN_KM for p in called)
        if found and (found.kind in 'ka' or not larger):
            return found
    return None


def find(country, place, region=''):
    """The town a calendar names ("PAMPLONA - MUTILVA": where the race starts), or None."""
    if not place or country not in _rows():
        return None
    if (whole := re.sub(r'\bdistrict\b', '', place, flags=re.I)) != place:  # "Limassol district"
        town = find(country, whole, region)
        return town and town._replace(kind='a')
    region = key(region)
    if found := _named(country, place, region):
        return found
    outside = re.sub(r'\([^)]*\)', ' ', place)
    if not region and (inside := re.search(r'\(([^)]+)\)', place)):
        region = key(inside[1])
    if found := _named(country, outside, region):
        return found
    parts = [part for part in re.split(r'\s[-–]|[-–]\s|[/,;]', outside) if key(part)]
    if len(parts) > 1:
        towns = [_named(country, part, region) for part in parts]
        regions = _country(country)[2]
        if around := next((key(part) for part, town in zip(parts, towns) if not town and key(part) in regions), None):
            towns = [_named(country, part, around) for part in parts]  # "Messinia, Kampos"
        towns = [town for town in towns if town]
        # The start, unless two parts are so far apart that one of them must be another town of that name.
        if towns:
            return towns[0] if all(distance(*towns[0][2:4], *town[2:4]) <= STAGE_KM for town in towns) else None
    # "TONGEREN-BORGLOON" is two neighbours; "UHARTE-ARAKIL" is one village, and not Uharte.
    halves = [_named(country, half, region) for half in outside.split('-')]
    if len(halves) == 2 and all(halves) and distance(*halves[0][2:4], *halves[1][2:4]) <= SAME_TOWN_KM:
        return halves[0]
    return None


def _phrases(name):
    words = key(re.sub(r'\bs(?:/|ur )\s*', 'sur ', name, flags=re.I)).split()
    return {' '.join(words[i:j]) for i in range(len(words)) for j in range(i + 1, min(len(words), i + 8) + 1)}


def french_town(name, lat, lon):
    """The commune near the FFC's point that the race is named after, or None ("Prix Roland Cornet")."""
    phrases = _phrases(name)
    near = {spelling: place.name for spelling, places in _country('FR')[0].items() for place in places
            if abs(place.lat - lat) < .2 and distance(lat, lon, place.lat, place.lon) <= SAME_TOWN_KM}
    if whole := [spelling for spelling in near if spelling in phrases and len(spelling) > 2 and spelling not in RACE_WORDS - CITIES]:
        return near[max(whole, key=len)]
    # "Grand Prix de Romans" for Romans-sur-Isère, when only one commune nearby begins like that.
    begins = collections.defaultdict(set)
    for spelling in near:
        parts = spelling.split()
        for size in range(1, len(parts)):
            if parts[size - 1] not in ARTICLES and len(parts[size - 1]) > 4 and parts[size - 1] not in RACE_WORDS and (start := ' '.join(parts[:size])) in phrases:
                begins[start].add(spelling)
    longest = max(begins, key=len, default=None)
    return near[next(iter(begins[longest]))] if longest and len(begins[longest]) == 1 else None


@lru_cache(maxsize=1)
def _departments():
    rows = (line.split('\t') for line in DEPARTMENTS.read_text(encoding='utf-8').splitlines())
    return {key(name): Department(name, *map(float, numbers)) for name, *numbers in rows}


def race_point(name, lat, lon, department):
    """(lat, lon, department, precision, km within which an earlier position stays) from the FFC's point.

    Some event pages show the organiser's address: "Hautes Alpes - Veynes - Superdévoluy" at the committee in
    Marseille. When the race's name says another department, far from the point, the name counts.
    """
    phrases = _phrases(name)
    named = _departments().get(max(phrases & _departments().keys(), key=len, default=None))
    if not named or distance(lat, lon, named.lat, named.lon) <= named.radius + NEXT_DOOR_KM:
        return lat, lon, department, 'town', MOVED_KM
    for spelling in sorted(phrases - RACE_WORDS, key=len, reverse=True):
        towns = [p for p in _country('FR')[0].get(spelling, ()) if distance(p.lat, p.lon, named.lat, named.lon) <= named.radius]
        if len(spelling) > 2 and len(towns) == 1:
            return towns[0].lat, towns[0].lon, named.name, 'town', MOVED_KM
    return named.lat, named.lon, named.name, 'area', named.radius


def ffc_points(sources):
    """FFC event number -> (lat, lon, department) from the event pages read so far."""
    details = [record['ffcDetail'] for record in sources.values() if record.get('ffcDetail')]
    return {d['officialEventId']: (d['lat'], d['lon'], d['place']) for d in details if d.get('lat') is not None}


def _ffc_number(race):
    if str(race.get('officialEventId') or '').startswith('FR-FFC-'):
        return race['officialEventId']
    return next(
        ('FR-FFC-' + event_id(race[k]) for k in ('sourceUrl', 'updateSourceUrl') if race.get(k) and event_id(race[k])), None)


def _follow_ffc(race, lat, lon, department, precision, around):
    """The FFC's own point, and the town it stands for. A town of the last edition counts until the race clearly moves."""
    in_town = race.get('lat') is not None and race.get('precision') == 'town'
    moved = in_town and distance(lat, lon, race['lat'], race['lon']) > around
    if moved or not in_town:
        race.update(lat=lat, lon=lon, precision=precision)
    misread = key(race.get('place')) in RACE_WORDS - CITIES  # "Open HOMMES ET FEMMES" is not in the village of Hommes
    if moved or misread or not race.get('place') or key(race['place']) == key(department):
        if town := french_town(race['name'], lat, lon):
            race.update(place=town, region=race.get('region') or department)
        elif moved or misread:
            race['place'] = department


def locate(confirmed, points):
    """Put this season's published races on the map; returns the IDs changed.

    The change history does not list them: it is what the website announces to
    visitors, and a pin on the map is not news about the race.
    """
    changed = []
    for rid, race in confirmed.items():
        before = dict(race)
        number = _ffc_number(race)
        if number in points:
            _follow_ffc(race, *race_point(race['name'], *points[number]))
        # The place of an FFC race is its department: "Vienne" is not the town of that name.
        elif not number and (race.get('lat') is None or race.get('precision') == 'country') and (
                town := find(race['countryCode'], race.get('place'), race.get('region') or '')):
            race.update(lat=town.lat, lon=town.lon, precision='area' if town.kind == 'a' else 'town')
        if race != before:
            changed.append(rid)
    return changed
