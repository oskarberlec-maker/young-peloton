"""Build data/places.tsv.gz, the list of European places that `locations.py` reads, and data/departments.tsv. Run by hand,
not by the daily workflow.

    py scripts/source-sync/build_places.py <directory with the GeoNames files>

Needs cities500.zip, admin1CodesASCII.txt, admin2Codes.txt and the zip files of
the countries in DETAILED from https://download.geonames.org/export/dump/
(GeoNames, CC BY 4.0). Every country is listed by its places above 500
inhabitants; a country in DETAILED also by the smaller places its calendars
name. What GeoNames does not settle comes from the 2026 archive: organisers and
federations write a place the same way again.
"""
import collections
import gzip
import io
import json
import re
import sys
import zipfile
from pathlib import Path

from locations import DEPARTMENTS, FILE, SAME_TOWN_KM, distance, find, key

ROOT = Path(__file__).resolve().parents[2]
COUNTRIES = ('AD AL AT BA BE BG CH CY CZ DE DK EE ES FI FR GB GR HR HU IE IT LT LU LV MC MD ME MK MT NL NO PL PT RO RS SE SI SK SM XK').split()
VILLAGES = ('PPL', 'PPLL')
SEATS = ('PPLC', 'PPLA', 'PPLA2', 'PPLA3', 'PPLA4')
COMMUNES = ('ADM2', 'ADM3', 'ADM4')
# Country -> the feature codes that its own file adds: communes, and the villages where calendars name them.
DETAILED = {'FR': ('ADM4',), 'ES': ('PPLA3', 'ADM3', *VILLAGES), 'CH': ('PPLA3', 'ADM3', *VILLAGES), 'DK': ('PPLA2', *VILLAGES),
            'BE': ('ADM4',), 'PT': ('ADM3',), 'IT': ('PPLA3', 'ADM3'), 'DE': ('PPLA4', 'ADM4'), 'AT': ('PPLA3', 'ADM3'), 'NL': ('ADM2',),
            'RO': ('PPLA2', 'ADM2'), 'CY': VILLAGES, 'SE': ('ADM4',)}
# Two official languages, or an alphabet that calendars also write in Latin letters.
OTHER_SPELLINGS = ('BE', 'BG', 'CH', 'CY', 'ES', 'GR', 'IE', 'LU', 'MK', 'RS')
LATIN = re.compile("^[A-Za-zÀ-ɏḀ-ỿ' .()/-]{3,40}$")
ALPHABETS = {**dict.fromkeys(('GR', 'CY'), re.compile("^[Ͱ-Ͽἀ-῿' .()/-]{3,40}$")),
             **dict.fromkeys(('BG', 'MK', 'RS', 'ME', 'BA'), re.compile("^[Ѐ-ӿ' .()/-]{3,40}$"))}
# GeoNames has these departments in English, or spelled differently.
FRENCH_NAMES = {'21': "Côte-d'Or", '2A': 'Corse-du-Sud', '2B': 'Haute-Corse', '31': 'Haute-Garonne', '41': 'Loir-et-Cher',
                '54': 'Meurthe-et-Moselle', '59': 'Nord', '84': 'Vaucluse', '95': "Val-d'Oise"}
REGION_WORDS = re.compile(r'^(?:provinc(?:ia|e|ie) (?:de |d |da |di |of |van )?|canton (?:of |de |du )?|region |kanton )|(?: province| region| county| canton)$')


def lines(folder, name):
    archive = folder / f'{name}.zip'
    if archive.exists():
        yield from (line.rstrip('\n').split('\t') for line in io.TextIOWrapper(zipfile.ZipFile(archive).open(f'{name}.txt'), encoding='utf-8'))


def spellings(p):
    alphabet = ALPHABETS.get(p[8])
    return {key(alt) for alt in (p[2], *p[3].split(',')) if (LATIN.match(alt) or (alphabet and alphabet.match(alt))) and not re.fullmatch(r'[A-Z]{3}', alt)}


def regions(folder):
    """Code -> every name of a first or second level region ("ES.60.CS": castellon, castello)."""
    names = collections.defaultdict(set)
    for file in ('admin1CodesASCII.txt', 'admin2Codes.txt'):
        for line in (folder / file).read_text(encoding='utf-8').splitlines():
            code, *spelled, _ = line.split('\t')
            if code[:2] in COUNTRIES:
                names[code] |= {key(name) for name in spelled}
                if (short := code.split('.')[-1]).isalpha():
                    names[code].add(short.lower())
    for country in DETAILED:
        for p in lines(folder, country):
            if p[7] == 'ADM1' or (p[7] == 'ADM2' and country in ('ES', 'IT')):
                names['.'.join([country, p[10], p[11]] if p[7] == 'ADM2' else [country, p[10]])] |= spellings(p)
    return {code: sorted({REGION_WORDS.sub('', name) for name in found} - {''}) for code, found in names.items()}


def places(folder):
    """One row for each place; a commune and the town it is named after are one place."""
    found = [(p, True) for country, codes in DETAILED.items() for p in lines(folder, country) if p[7] in codes]
    found += [(p, False) for p in lines(folder, 'cities500') if p[8] in COUNTRIES and p[8] != 'FR' and p[7] != 'PPLX']
    # The seat of a commune is the best point, then the commune itself, then other towns, then villages.
    found.sort(key=lambda f: (0 if f[0][7] in SEATS else 1 if f[0][7] in COMMUNES else 2 + f[1], -int(f[0][14])))
    known = collections.defaultdict(list)
    for p, detailed in found:
        country, shown, lat, lon = p[8], re.sub(' socken$', '', p[1]), float(p[4]), float(p[5])
        name = key(shown)
        if len(name) < 2:
            continue
        population = int(p[14])
        village = detailed and p[7] in VILLAGES
        others = spellings(p) - {name} if country != 'FR' and not village and (population >= 10000 or country in OTHER_SPELLINGS) else set()
        for old in known[country, name]:
            away = distance(lat, lon, old['lat'], old['lon'])
            if away <= SAME_TOWN_KM or (away <= 40 and old['commune'] and old['region'] == p[10:12]):
                old['population'] = max(old['population'], population)
                old['others'] |= others
                break
        else:
            known[country, name].append({'kind': 'v' if village else 't', 'shown': shown, 'lat': lat, 'lon': lon, 'population': population,
                                         'region': p[10:12], 'others': others, 'commune': p[7] in SEATS + COMMUNES})
    for (country, name), rows in sorted(known.items()):
        for row in rows:
            french = country == 'FR'
            # Two digits of the population are enough to tell a city from a village.
            yield (country, row['kind'], row['shown'] if french else name, row['lat'], row['lon'], int(float(f"{row['population']:.1e}")),
                   '' if french else '.'.join(filter(None, row['region'])), '|'.join(sorted(o for o in row['others'] if len(o) > 2)))


def departments(folder):
    """French departments with a name of several words: the middle of their communes and the distance of the farthest."""
    names, communes = {}, collections.defaultdict(list)
    for p in lines(folder, 'FR'):
        if p[7] == 'ADM2':
            names[p[11]] = FRENCH_NAMES.get(p[11], p[1])
        elif p[7] == 'ADM4':
            communes[p[11]].append((float(p[4]), float(p[5])))
    for code, name in sorted(names.items()):
        if len(key(name).split()) > 1:
            lat, lon = (sum(values) / len(values) for values in zip(*communes[code]))
            yield name, f'{lat:.2f}', f'{lon:.2f}', str(round(max(distance(lat, lon, *c) for c in communes[code])))


def archive_places():
    """Places of the 2026 races that GeoNames does not settle, with one known position each."""
    found = collections.defaultdict(set)
    for path in sorted((ROOT / 'public/data/2026').glob('events-*.json')):
        for race in json.loads(path.read_text(encoding='utf-8')):
            place, country, lat, lon, precision, region = race[4], race[5], race[16], race[17], race[18], race[19] or ''
            if country == 'FR' or not place or lat is None or precision not in ('town', 'area') or not key(place):
                continue
            # Where GeoNames knows the town its position is the better one: the archive has "La Palma (Murcia)" in Huelva.
            if not find(country, place, region):
                found[country, key(place), key(region)].add((lat, lon, precision))
    for (country, name, region), points in sorted(found.items()):
        if len(points) == 1:
            (lat, lon, precision), = points
            yield country, 'a' if precision == 'area' else 'k', name, float(lat), float(lon), 0, region, ''


def write(listed, regions):
    used = {code for row in listed if row[1] in 'tv' for code in (f'{row[0]}.{row[6]}', f'{row[0]}.{row[6].split(".")[0]}')}
    text = ''.join(f'{code}\t{"|".join(names)}\n' for code, names in sorted(regions.items()) if code in used)
    text += ''.join('\t'.join(f'{v:.2f}' if isinstance(v, float) else str(v) for v in row) + '\n' for row in listed)
    # mtime=0: the same input gives the same file.
    FILE.write_bytes(gzip.compress(text.encode(), 9, mtime=0))


def main(folder):
    DEPARTMENTS.write_text(''.join('\t'.join(row) + '\n' for row in departments(folder)), encoding='utf-8', newline='\n')
    known, listed = regions(folder), list(places(folder))
    write(listed, known)
    archive = list(archive_places())  # looks them up in the file just written
    write(archive + listed, known)
    print(len(archive), 'archive places,', len(listed), 'others,', FILE.stat().st_size, 'bytes')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
