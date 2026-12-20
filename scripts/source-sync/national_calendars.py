"""Read whole national federation calendars for the target season.

Individual source pages belong to one season: the 2027 edition of a race gets
a new federation record that no stored link points to. The national calendar
lists those records. Each reader turns one calendar into entries with the
federation's own event ID, name, dates, discipline and categories; `plan`
then matches them to races Young Peloton already knows.

Rules, deliberately conservative:
- Only road entries with an explicit U19 category of the matching sex count.
- A calendar entry matches a known race only by country, sex and the official
  name without edition numbers/years, and only within six weeks of the
  previous edition's anniversary. Several candidates are a review item.
- An existing 2027 edition gets the calendar dates as independent evidence;
  conflicting official dates are held for review by `conflicts.reconcile`.
- A known 2026 race without a 2027 edition gets one, unless the entry is a UCI
  class (the UCI calendar reader owns those) or might duplicate another 2027
  race on the same day.
- A junior road race Young Peloton does not know at all becomes a new 2027
  race only when the calendar class (or, where the class is shared with
  other ages, the name) leaves no doubt that it is a U19 road event, it has
  a complete date range and it cannot duplicate a 2027 race. Numbered days
  of one event ("DIA 1", "DIA 2") become one race. Everything else is listed
  in the report for a person.

Layouts checked on 2026-12-06 against the live calendars.
"""
import datetime as dt
import html
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit, parse_qs, parse_qsl

from core import canonical, normalized, validate

YEAR = 2027
WINDOW_DAYS = 42
MAX_PAGES_PER_READER = 40
MAX_DETAILS_PER_READER = 60
CLASS_CACHE_DAYS = 7
MAX_NEW_EDITIONS_PER_READER = 150
SEX = {'M': 'U19M', 'U19M': 'U19M', 'Ž': 'U19W', 'U19W': 'U19W'}
COMBINED = 'M/Ž'  # one record for the men's and women's junior races (Austria, Norway, Great Britain …)


def race_sexes(race):
    """Junior categories a stored race covers: one, or both for a combined M/Ž record."""
    if race.get('sex') == COMBINED:
        return {'U19M', 'U19W'}
    sex = SEX.get(race.get('sex'))
    return {sex} if sex else set()


COUNTRY_NAMES = {'IT': 'Italija', 'ES': 'Španija', 'BE': 'Belgija', 'NL': 'Nizozemska', 'NO': 'Norveška',
                 'PL': 'Poljska', 'AT': 'Avstrija'}
# Younger, older-only or non-road events are never a new U19 race.
NOT_U19_NAME = re.compile(r'\b(?:u ?1[0-7]|cadet[ea]?s?|kadete\w*|alevin\w*|infantil\w*|escolar\w*|principiant\w*|'
                          r'nieuwelingen|aspiranten|beloften|esordienti|allievi|giovanissimi|master\w*|'
                          r'veteran\w*|cicloturist\w*|cyclosportive|gran ?fondo|mtb|ciclocross|veldrit|pista|piste|'
                          r'talentsichtung\w*|trainingswedstrijd\w*|trainingsrennen|marcha)\b')
# Adult categories in a calendar's category list: juniors then race in an open field.
OPEN_FIELD = re.compile(r'\b(?:elite\w*|sub ?23|u ?23|seniors?|senioren|masters?|amateurs?|amateure|open|absolut[oa]s?)\b')
# Spanish calendars list each race's categories ("3.2 · Cadete, Cadete Fem., Junior").
JUNIOR_FIELDS = {'junior', 'junior fem'}
YOUTH_FIELDS = {'cadete', 'cadete fem', 'cadetes', 'cadetes fem'}
YOUTH_STATUS = ('New youth race: juniors race together with cadets (U17) only; '
                '2027 dates published in the official national federation calendar.')
OPEN_STATUS = ('New open race: juniors race together with riders of other categories, every licensed rider can enter; '
               '2027 dates published in the official national federation calendar.')
TIME_TRIAL_NAME = re.compile(r'\b(?:tijdrijden|tijdrit|crono\w*|kronoeskalada|contrarreloj|contrarellotge|contrarrellotge|cri|'
                             r'chrono|\w*zeitfahren|erlojupeko|bakketempo|lagtempo|temporitt)\b')
# A stage of a stage race listed as its own day ("… - ETAPA 3", "1. etapp").
STAGE_NAME = re.compile(r'\b(?:etapa|etape|etappe|etapp|stage)\s*\d*\b|\betapa\d+\b')
# "… DIA 1", "… - DIA", "(1º DIA)": numbered days of one event.
DAY_SUFFIX = re.compile(r'\s*[-–(]?\s*(?:\d+\s*[º°ª]?\s*)?\bdia\b(?:\s*\d+)?\s*\)?\s*$', re.I)
# An edition number that starts the name or one of its parts: "53. Int. Erlauftaler",
# "… 2026, 36. MEMORIAŁ …", "XIII Memoriał …, IV Memoriał …". Not a stage or round
# ("Youth Tour 1. etape", "II seria") and not a number inside a part ("UCI 1.2").
INNER_EDITION = re.compile(r'(^|[,;]\s*|\s[–-]\s*)(?:\d{1,3}\.\s*|(?=[ivxlc]+\s)(?!cc\s)c{0,3}(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})\s+)'
                           r'(?!(?:seria|serie|etap\w*|etape|stage|runde|lauf|tag|kolo|posms?|round|rennen|race|day|afd|afangi|leggur|heat)\b)(?=[a-z])')
JUNIOR_WORDS = r'(?:juniors?|juniores|junioren|junior|jun|u19|mj|wj)'
STOPWORDS = {'gran', 'premio', 'grand', 'prix', 'trofeo', 'trofeu', 'trophee', 'coppa', 'memorial', 'circuito',
             'giro', 'vuelta', 'volta', 'tour', 'ronde', 'della', 'delle', 'dell', 'del', 'de', 'la', 'di', 'van',
             'ciclista', 'ciclismo', 'citta', 'ciudad', 'ayuntamiento', 'challenge', 'classic', 'clasica', 'race',
             # Championship words name a kind of race, not which one (Campionat de Menorca vs de Sabadell).
             'campionat', 'campeonato', 'campionato', 'championnat', 'championship', 'championships',
             'meisterschaft', 'kampioenschap', 'mistrzostwa', 'txapelketa', 'txapelketak', 'femeni', 'femenino',
             'femenina', 'carrera', 'cursa', 'prueba', 'social'}


def calendar_key(name):
    """Official name without edition numbers, years, junior labels or punctuation.

    "59° COPPA BELRICETTO" and "60° COPPA BELRICETTO" are the same event;
    "DIA 1" and "DIA 2" stay distinct. A Belgian province suffix "(W)" is
    dropped because UCI names omit it.
    """
    # Ordinal marks first: normalization drops "°", which would leave "24".
    s = re.sub(r'\d+\s*[°º^ª]', ' ', html.unescape(name or ''))
    s = normalized(s)
    s = INNER_EDITION.sub(r'\1 ', s)
    s = re.sub(r'\s*\([a-z]{1,3}\)\s*$', '', s)
    s = re.sub(r'(?<!\d)(?:19|20)\d{2}(?!\d)', ' ', s)
    s = re.sub(r"[\"'`´’‘“”.,;:()\[\]/\\_+&!?*-]+", ' ', s)
    # Explicit ordinals anywhere: 59°, 51^, 46a, 4th, 3e, 32º.
    s = re.sub(r'(?<!\S)\d+\s*(?:°|º|ª|\^|a|o|st|nd|rd|th|e|eme|er|re)(?=\s|$)', ' ', s)
    tokens = s.split()
    # A bare number or roman numeral that starts the name is an edition number.
    while tokens and re.fullmatch(r'\d+|[ivxlc]+', tokens[0]) and len(tokens) > 1:
        tokens.pop(0)
    tokens = [t for t in tokens if not re.fullmatch(JUNIOR_WORDS, t)]
    return ' '.join(tokens)


def race_key(country, name):
    """KNWU race names are "<event> — <race>"; the race part changes every year."""
    if country == 'NL':
        name = (name or '').split(' — ')[0]
    return calendar_key(name)


def distinctive(key):
    return {t for t in key.split() if len(t) >= 4 and t not in STOPWORDS}


def _days(a, b):
    return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days


def _anniversary(date):
    """Same weekday one year later (races keep their weekend)."""
    return (dt.date.fromisoformat(date) + dt.timedelta(days=364)).isoformat()


def _text(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).split())


def _entry(**fields):
    fields.setdefault('enddate', fields.get('date'))
    return fields


# --------------------------------------------------------------------- readers

class FCI:
    """Federazione Ciclistica Italiana: monthly road search, 15 entries per page."""
    name, country, adapter = 'FCI', 'IT', 'national-calendar-fci-v1'
    host = 'www.federciclismo.it'
    months = {m: i for i, m in enumerate(('gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio',
                                           'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre'), 1)}

    def seeds(self):
        return ['https://www.federciclismo.it/ricerca-gare/?' +
                urlencode({'site': 'strada_it', 'mese': f'{m:02d}', 'anno2': YEAR}) for m in range(1, 13)]

    def parse(self, body, url):
        entries, more = [], []
        for m in re.finditer(r'<a class="wp-race-info fci-race-result" href="([^"]+)">(.*?)</a>', body, re.S):
            href, block = html.unescape(m.group(1)), m.group(2)
            day = re.search(r'fci-race-day">\s*(\d{1,2})\s*<', block)
            month = re.search(r'fci-race-month">\s*([A-Za-z]+)\s*<', block)
            year = re.search(r'fci-race-year">\s*(\d{4})\s*<', block)
            name = re.search(r'wp-race-details">(.*?)</div>', block, re.S)
            ident = re.search(r'ID Gara:\s*(\d{1,12})', block)
            cls = re.search(r'Classe:\s*([^<]*)<', block)
            discipline = re.search(r'wp-race-class"[^>]*>([^<]*)<', block)
            location = re.search(r'wp-race-location">\s*<strong>(.*?)</strong>\s*<span>(.*?)</span>', block, re.S)
            if not all((day, month, year, name, ident)) or month.group(1).lower() not in self.months:
                continue
            try:
                date = dt.date(int(year.group(1)), self.months[month.group(1).lower()], int(day.group(1))).isoformat()
                detail = canonical(urljoin(url, href))
            except ValueError:
                continue
            if urlsplit(detail).hostname != self.host or parse_qs(urlsplit(detail).query).get('raceid') != [ident.group(1)]:
                continue
            category = _text(cls.group(1)) if cls else ''
            stage = category.lstrip('(').startswith('2')
            entries.append(_entry(eventId=ident.group(1), name=_text(name.group(1)), date=date,
                                  enddate=None if stage else date, discipline=_text(discipline.group(1)) if discipline else '',
                                  category=category, sexes=self.sexes(category), uci=self.uci(category),
                                  road=bool(discipline) and normalized(discipline.group(1)) == 'strada',
                                  place=_text(location.group(2)) if location else '',
                                  region=_text(location.group(1)) if location else '',
                                  sourceUrl=detail, calendarUrl=url))
        pages = re.search(r'Pagina\s+1\s+di\s+(\d{1,3})', body)
        if pages and parse_qs(urlsplit(url).query).get('pagina', ['1']) == ['1']:
            query = parse_qs(urlsplit(url).query)
            for n in range(2, min(int(pages.group(1)), 10) + 1):
                more.append(url.split('?')[0] + '?' + urlencode({**{k: v[0] for k, v in query.items()}, 'pagina': n}))
        return entries, more

    @staticmethod
    def sexes(category):
        c = normalized(category)
        if not re.search(r'\bjunior\w*|\b[mw]j\b', c):
            return set()
        if re.search(r'\bdonne\b|\bwj\b|\bwomen\b', c):
            return {'U19W'}
        return {'U19M'}

    @staticmethod
    def uci(category):
        return bool(re.search(r'\b[MW]J\b|\bCup\b', category))

    @staticmethod
    def new_race_class(entry, sex):
        # "(1.14) Juniores", "(2.14) Juniores a tappe", "(1,1 WJ) Donne Juniores".
        category = normalized(entry['category'])
        if sex == 'U19W':
            return bool(re.search(r'\bwj\b', category) or (re.search(r'\bdonne\b', category) and re.search(r'\bjunior', category)))
        return bool(re.search(r'\b[12][.,]14\b|\bmj\b', category)) and not re.search(r'\bdonne\b', category)

    def needs_detail(self, entry):
        return entry['enddate'] is None

    def parse_detail(self, body, entry):
        """The event page states the full range and whether it was cancelled."""
        text = _text(body)
        m = re.search(r'ID Gara:\s*' + re.escape(entry['eventId']) +
                      r'\s*\|?\s*Data:\s*(\d{2}/\d{2}/\d{4})(?:\s*[-–]\s*(\d{2}/\d{2}/\d{4}))?', text)
        if not m:
            return None
        start = dt.datetime.strptime(m.group(1), '%d/%m/%Y').date().isoformat()
        end = dt.datetime.strptime(m.group(2) or m.group(1), '%d/%m/%Y').date().isoformat()
        if start != entry['date']:
            return None
        approval = re.search(r'Approvazione:\s*([A-Za-z ]{3,40}?)\s+(?:ORGANIZZATORE|[A-Z][a-z]+:)', text)
        cancelled = bool(approval and re.search(r'annullat', approval.group(1), re.I))
        return {'date': start, 'enddate': end, 'cancelled': cancelled}


class RFEC:
    """Real Federación Española de Ciclismo: one season page with every event."""
    name, country, adapter = 'RFEC', 'ES', 'national-calendar-rfec-v1'
    host = 'rfec.com'
    months = {m: i for i, m in enumerate(('ENE', 'FEB', 'MAR', 'ABR', 'MAY', 'JUN', 'JUL', 'AGO', 'SEP', 'OCT',
                                           'NOV', 'DIC'), 1)}

    slug = 'rfec'

    def seeds(self):
        return [f'https://{self.host}/index.php/es/smartweb/seccion/calendario/{self.slug}/{YEAR}/0/0/0']

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and f'/smartweb/seccion/calendario/{self.slug}/' in p.path

    def parse(self, body, url):
        # Dates on the page carry no year: only the season page itself may be read.
        if not urlsplit(url).path.rstrip('/').endswith(f'/calendario/{self.slug}/{YEAR}/0/0/0'):
            raise ValueError('Not the requested season page')
        entries = []
        modals = {m.group(1): m.group(2) for m in re.finditer(
            r'<div class="modal fade" id="prueba(\d+)"(.*?)(?=<div class="modal fade" id="prueba|<tr\b|$)', body, re.S)}
        for m in re.finditer(r'<tr[^>]*>\s*(<td data-toggle="modal" data-target="#prueba(\d+)".*?)</tr>', body, re.S):
            row, pid = m.group(1), m.group(2)
            cells = [_text(c) for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
            if len(cells) < 6:
                continue
            dates = re.findall(r'(\d{2})\s+([A-Z]{3})', cells[0])
            # The event page link is only shown while registration is open;
            # otherwise the season calendar itself is the official record.
            link = re.search(r'href="(https://' + re.escape(self.host) + r'/index\.php/(?:es/)?smartweb/inscripciones/prueba/'
                             + pid + r'-[^"]*)"', row)
            modal = modals.get(pid, '')
            cats = re.search(r'CATEGOR[^:<]*:\s*</b></span>(.*?)</p>', modal, re.S)
            if not dates or len(dates) > 2 or any(mon not in self.months for _, mon in dates) or not cats:
                continue
            try:
                start, end = (dt.date(YEAR, self.months[mon], int(day)).isoformat() for day, mon in (dates[0], dates[-1]))
                source = canonical(html.unescape(link.group(1))) if link else url
            except ValueError:
                continue
            if start > end:
                continue
            categories = _text(cats.group(1))
            kind = cells[3]
            where = re.fullmatch(r'(.*?)\s*\(([^()]*)\)', cells[5])
            entries.append(_entry(eventId=pid, name=cells[4], date=start, enddate=end, discipline=cells[1],
                                  category=kind + ' · ' + categories, sexes=self.sexes(categories),
                                  uci=bool(re.search(r'\b[MW]J\b', kind)), road=normalized(cells[1]) == 'carretera',
                                  place=where.group(1) if where else cells[5], region=where.group(2) if where else '',
                                  sourceUrl=source, calendarUrl=url))
        return entries, []

    @staticmethod
    def sexes(categories):
        values = {normalized(v).rstrip('.') for v in categories.split(',')}
        result = set()
        if 'junior' in values:
            result.add('U19M')
        if 'junior fem' in values:
            result.add('U19W')
        return result

    @staticmethod
    def new_race_class(entry, sex):
        # 1.14/2.14 junior men, 1.15/1.16 women's classes that list junior
        # women, or a UCI WJ class; never master (1.25) or school (CEDE) events.
        # Regional class codes ("6.5.", "14.C") count when juniors are the only
        # listed category.
        listed = listed_categories(entry)
        return bool(re.match(r'[12]\.1[456]\b|[12]\.\d+\.? ?WJ\b', entry['category'])
                    or (_own_junior(sex) in listed and listed <= JUNIOR_FIELDS))

    @staticmethod
    def youth_race(entry, sex):
        # Juniors and cadets only: a youth race, never one with schools or adults.
        listed = listed_categories(entry)
        return _own_junior(sex) in listed and bool(listed & YOUTH_FIELDS) and listed <= JUNIOR_FIELDS | YOUTH_FIELDS

    def needs_detail(self, entry):
        return False


class CyclingVlaanderen:
    """Cycling Vlaanderen: the season list behind cycling.vlaanderen/competitie/kalender."""
    name, country, adapter = 'Cycling Vlaanderen', 'BE', 'national-calendar-cycling-vlaanderen-v1'
    host = 'cycling.vlaanderen'
    MEN = re.compile(r'^(?:[12]\.14(?:\.\d+)?|MJ\d.*)$')
    WOMEN = re.compile(r'^(?:[12]\.16J?|WJ\d.*)$')
    PROVINCES = {'A': 'Antwerpen', 'O': 'Oost-Vlaanderen', 'W': 'West-Vlaanderen', 'VB': 'Vlaams-Brabant',
                 'LB': 'Limburg', 'B': 'Brussel'}

    @staticmethod
    def new_race_class(entry, sex):
        # Plain 1.16 is any women's race (U17 girls too): a new race needs the
        # junior-only class or the junior category in its name.
        if sex == 'U19W' and not re.match(r'[12]\.16J|WJ', entry['category']):
            return bool(re.search(r'\bjunior\w*', normalized(entry['name'])))
        return True

    def seeds(self):
        return ['https://cycling.vlaanderen/actions/cycling-api-module/api?' + urlencode(
            {'method': 'races.json', 'from_date': f'{YEAR}-01-01', 'to_date': f'{YEAR}-12-31',
             'provinces': '', 'categories': ''})]

    def parse(self, body, url):
        try:
            races = json.loads(body)['data']['races']
        except (ValueError, KeyError, TypeError):
            return [], []
        entries = []
        for race in races if isinstance(races, list) else []:
            # Requests ("aanvragen") are not yet approved calendar entries.
            if not isinstance(race, dict) or race.get('status') != 'active' or race.get('is_request'):
                continue
            code, date, name, rid = (str(race.get(k) or '') for k in ('category', 'date', 'description_2', 'id'))
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not date.startswith(str(YEAR)) or not rid.isdigit() or not name:
                continue
            sexes = {'U19M'} if self.MEN.match(code) else {'U19W'} if self.WOMEN.match(code) else set()
            # Race names are "<TOWN> (<province>)" or "<title> - <TOWN> (<province>)".
            province = re.search(r'\(([A-Z]{1,3})\)\s*$', name)
            town = re.sub(r'\s*\([A-Z]{0,3}\)\s*$', '', name).split(' - ')[-1].split(',')[0].strip()
            road = not re.match(r'^(?:VELD|PISTE|BMX|MTB|GCX|PA$|CLUBK)', code)
            entries.append(_entry(eventId=rid, name=name, date=date, discipline=str(race.get('description', '')),
                                  category=code, sexes=sexes, uci=bool(re.match(r'^[MW]J', code)), road=road,
                                  place=town, region=self.PROVINCES.get(province.group(1), '') if province else '',
                                  sourceUrl='https://cycling.vlaanderen/actions/cycling-api-module/api?' +
                                            urlencode({'method': f'races/{rid}.json'}),
                                  calendarUrl=url))
        return entries, []

    def needs_detail(self, entry):
        return False


class KNWU:
    """KNWU (NL): mijn.knwu.nl renders its calendar from the Foys platform API.

    The federation ID is published in the public app configuration of
    mijn.knwu.nl (api.foys.io/foys/api/v2/pub/my-environment/a2ba11d9-...).
    Junior road races are listed newest first; reading stops below the season.
    Only approved races count: organisers enter "Draft"/"Pending" races long
    before KNWU approves them.
    """
    name, country, adapter = 'KNWU', 'NL', 'national-calendar-knwu-v1'
    host = 'api.foys.io'
    FEDERATION = '2e38d9ea-84bb-452a-b58b-669352b0a2c6'
    headers = {'X-FederationID': FEDERATION, 'X-OrganisationId': FEDERATION, 'Accept': 'application/json'}
    # U18/U19 (1e/2e jaars Junior) and Men/Women Junior 17/18, both genders.
    JUNIOR_CATEGORIES = (26, 27, 28, 29, 143, 144, 181, 182)
    APPROVED = {'Approved', 'Scheduled', 'Finished'}
    PAGE, MAX_SKIP = 100, 3000
    BASE = 'https://api.foys.io/cycling/public-api/v1/races?'

    def page_url(self, skip):
        query = [('sorting', 'date desc'), ('maxResultCount', self.PAGE), ('skipCount', skip),
                 ('raceDisciplineIds[0].value', 1)]
        query += [(f'raceCategoryIds[{i}].value', c) for i, c in enumerate(self.JUNIOR_CATEGORIES)]
        return self.BASE + urlencode(query)

    def seeds(self):
        return [self.page_url(0)]

    @staticmethod
    def sexes(race):
        result = set()
        for category in race.get('raceCategories') or []:
            if re.search(r'junior|\bu1[89]\b', str(category.get('categoryName', '')), re.I):
                result |= {'Male': {'U19M'}, 'Female': {'U19W'}}.get(category.get('categoryGender'), set())
        return result

    def parse(self, body, url):
        try:
            data = json.loads(body)
            items, total = data['items'], int(data['totalCount'])
        except (ValueError, KeyError, TypeError):
            return [], []
        entries = []
        for race in items if isinstance(items, list) else []:
            if not isinstance(race, dict):
                continue
            date, event, rid = str(race.get('date') or '')[:10], race.get('eventId'), race.get('id')
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not isinstance(event, int) or not isinstance(rid, int):
                continue
            if not date.startswith(str(YEAR)):
                continue
            event_name = ' '.join(str(race.get('eventName') or '').split())
            race_name = ' '.join(str(race.get('name') or '').split()).rstrip(' -')
            entries.append(_entry(eventId=str(rid), knwuEvent=event, name=f'{event_name} — {race_name}' if race_name else event_name,
                                  eventName=event_name, date=date, discipline=str(race.get('disciplineName') or ''),
                                  category=str(race.get('classificationName') or ''), sexes=self.sexes(race),
                                  uci='uci' in normalized(str(race.get('classificationName') or '')),
                                  road=race.get('disciplineName') == 'Wegwielrennen',
                                  pending=race.get('status') not in self.APPROVED, cancelled=race.get('status') == 'Canceled',
                                  sourceUrl=f'https://mijn.knwu.nl/calendar/events/{event}', calendarUrl=url))
        skip = int(parse_qs(urlsplit(url).query).get('skipCount', ['0'])[0])
        dates = [str(r.get('date') or '')[:10] for r in items if isinstance(r, dict)]
        more = []
        # Newest first: continue while this page still reached into the season.
        if dates and min(dates) >= f'{YEAR}-01-01' and skip + self.PAGE < total and skip + self.PAGE <= self.MAX_SKIP:
            more.append(self.page_url(skip + self.PAGE))
        return entries, more

    @staticmethod
    def new_race_class(entry, sex):
        # Only approved races in the junior categories are read at all.
        return True

    @staticmethod
    def event_page(url):
        # mijn.knwu.nl renders event pages in the browser from the same API.
        p = urlsplit(url)
        return p.hostname == 'mijn.knwu.nl' and bool(re.fullmatch(r'/calendar/events/\d{1,8}/?', p.path))

    def finalize(self, entries):
        """One entry per event and sex: a multi-day event spans its races' dates."""
        groups = defaultdict(list)
        for entry in entries:
            for sex in entry['sexes'] or {''}:
                groups[(entry['knwuEvent'], sex)].append(entry)
        result = []
        for (event, sex), races in groups.items():
            approved = [r for r in races if not r['pending'] and not r['cancelled']]
            chosen = approved or races
            first = min(chosen, key=lambda r: r['date'])
            result.append({**first, 'eventId': f'{event}-{sex or "none"}', 'knwuEvent': event,
                           'name': first['name'] if len(chosen) == 1 else first['eventName'],
                           'date': min(r['date'] for r in chosen), 'enddate': max(r['date'] for r in chosen),
                           'sexes': {sex} if sex else set(), 'road': any(r['road'] for r in chosen),
                           'uci': any(r['uci'] for r in chosen), 'pending': not approved,
                           'cancelled': bool(not approved and all(r['cancelled'] for r in races))})
        return result

    def needs_detail(self, entry):
        return False


class SpanishRegion(RFEC):
    """A Spanish regional federation on the RFEC platform (same page layout and event IDs).

    Regional calendars add the regional junior races the national one leaves out.
    Until a region publishes its season, its calendar redirects to the previous one.
    """
    id_prefix = 'RFEC'

    def __init__(self, name, host, slug):
        self.name, self.host, self.slug = name, host, slug
        self.adapter = f'national-calendar-{slug}-v1'


SPANISH_REGIONS = (
    ('FCCV', 'fccv.es', 'valenciana'), ('FAC', 'andaluciaciclismo.com', 'andalucia'),
    ('FVC', 'fvascicli.eus', 'euskadi'), ('FNC', 'fnciclismo.es', 'navarra'),
    ('FCC', 'fcciclismo.com', 'cantabria'), ('FCYLC', 'fedciclismocyl.com', 'castillaleon'),
    ('FCRM', 'yosoyciclista.com', 'murcia'), ('FCIB', 'www.webfcib.es', 'baleares'),
    ('FARC', 'www.aragonciclismo.com', 'aragon'), ('FCCLM', 'yosoyciclista.com', 'castillalamancha'),
    ('FCPA', 'ciclismoasturiano.es', 'asturias'), ('FGC', 'www.fgalegaciclismo.es', 'galicia'),
    ('FEXC', 'www.ciclismoextremadura.es', 'extremadura'), ('FMC', 'fmciclismo.com', 'madrid'),
)


class SwissCycling:
    """Swiss Cycling: the complete road season as one table with per-race categories."""
    name, country, adapter = 'Swiss Cycling', 'CH', 'national-calendar-swiss-cycling-v1'
    host = 'www.swiss-cycling.ch'
    ROW = re.compile(r'<tr id="id-(\d{1,8})"[^>]*>(.*?)</tr>', re.S)

    def seeds(self):
        return [f'https://{self.host}/de/veranstaltungen/kalender/?' +
                urlencode({'discipline': 'strasse', 'y': YEAR, 'complete_year': 'true'})]

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and p.path.startswith('/de/veranstaltungen/kalender') and \
            parse_qs(p.query).get('y', [str(YEAR)]) == [str(YEAR)] and 'race' not in parse_qs(p.query)

    def event_page(self, url):
        # "?race=9667": the same season table again, opened at one race (old host too).
        p = urlsplit(url)
        return (p.hostname in (self.host, 'swisscycling.ch') and p.path.startswith('/de/veranstaltungen/kalender')
                and 'race' in parse_qs(p.query))

    def parse(self, body, url):
        entries = []
        for m in self.ROW.finditer(body):
            rid, row = m.groups()
            cells = [_text(c) for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
            day = re.search(r'data-text="(\d{2})\.(\d{2})\.(\d{4})"', row)
            if len(cells) < 6 or not day or int(day.group(3)) != YEAR:
                continue
            try:
                date = dt.date(int(day.group(3)), int(day.group(2)), int(day.group(1))).isoformat()
            except ValueError:
                continue
            groups = [html.unescape(g) for g in re.findall(r"<abbr title='([^']*)'>", row)]
            sexes = set()
            if any(re.search(r'\bU19 Männer\b', g) for g in groups):
                sexes.add('U19M')
            if any(re.search(r'\bU19 Frauen\b|\bU19 \+ U17 Frauen\b', g) for g in groups):
                sexes.add('U19W')
            place = re.sub(r'\s*Sélectionnez une option…\s*$', '', cells[2])
            entries.append(_entry(eventId=rid, name=cells[1], date=date, discipline=cells[3],
                                  category=cells[4] + ' · ' + ', '.join(groups), groups=groups, sexes=sexes,
                                  uci=bool(re.match(r'[MW]J\b', cells[4])), road=normalized(cells[3]) == 'strasse',
                                  place=re.sub(r'\s+[A-Z]{2}$', '', place), region='',
                                  sourceUrl=f'https://{self.host}/de/veranstaltungen/kalender/?' +
                                            urlencode({'race': rid, 'discipline': 'strasse', 'complete_year': 'true'}),
                                  calendarUrl=url))
        return entries, []

    @staticmethod
    def new_race_class(entry, sex):
        # A junior field of its own (not merged with elite or master riders) in a
        # national or UCI race; weekly club training races are not added.
        if normalized(entry['category']).startswith('regional'):
            return False
        own = r'U19 Männer' if sex == 'U19M' else r'U19 Frauen|U19 \+ U17 Frauen \(FB\)'
        return any(re.fullmatch(own, g.strip()) for g in entry.get('groups', ()))

    def needs_detail(self, entry):
        return False


class BelgianCycling:
    """Belgian Cycling: the national calendar (both regions, UCI and interclub races).

    Read from the JSON feed its own calendar page loads (one Google sheet per season).
    Stage races are listed once per day.

    The feed fills in only once the season's sheet goes live; before that the
    federation publishes the season as a PDF on the calendar page. An empty feed
    therefore means "not yet published", and a season PDF goes to manual review
    (its multi-column layout is not read automatically).
    """
    name, country, adapter = 'Belgian Cycling', 'BE', 'national-calendar-belgian-cycling-v1'
    host = 'www.belgiancycling.be'
    SHEET = '1tb5eU28qhBTp293r6iSaeDZX2TeWSXfp50mqRQiHRP4'
    PAGE = f'https://{host}/disciplines/weg/kalender/'
    PDF_LINK = re.compile(r'href=["\']([^"\'<>\s]+\.pdf)["\']', re.I)

    def __init__(self):
        self.feed_empty, self.season_pdf = False, None

    def seeds(self):
        return [f'https://{self.host}/wp-json/belgiancycling/v1/results?' + urlencode(
            {'ids': self.SHEET, 'competition_ids': 'all', 'lang': 'nl', 'order': 'ASC',
             'start': f'{YEAR}-01-01', 'end': f'{YEAR}-12-31'})]

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and p.path.rstrip('/') == '/disciplines/weg/kalender'

    def season_document(self, body, url):
        """The season's calendar PDF linked from the calendar page, if any."""
        for href in self.PDF_LINK.findall(body):
            link = urljoin(url, html.unescape(href))
            p = urlsplit(link)
            file = p.path.rsplit('/', 1)[-1].lower()
            if (p.scheme == 'https' and p.hostname == self.host and re.search(r'kalender|calendrier', file)
                    and re.search(rf'(?<!\d){YEAR}(?!\d)', file)):
                return link
        return None

    def empty_season(self):
        """Called when the reader found no entries: say why instead of reporting an empty calendar."""
        if not self.feed_empty:
            return None
        review = []
        if self.season_pdf:
            data = self.transcription()
            changed = f' A new version replaced the transcribed one ({data["pdfUrl"]}); update data/belgian-calendar-{YEAR}.json.' if data else ''
            review.append({'sourceUrl': self.season_pdf, 'category': 'pdf_2027_review',
                           'reason': f'{self.name} published its {YEAR} road calendar only as a PDF; the season feed is '
                                     'still empty. Compare its junior races (MJ/WJ, 1.14, 1.16 junior) with the calendar by hand.' + changed})
        return {'unpublished': True, 'review': review}

    def transcription(self):
        """A hand transcription of the season PDF (data/belgian-calendar-YEAR.json), if one exists."""
        path = Path(__file__).resolve().parent / 'data' / f'belgian-calendar-{YEAR}.json'
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return None

    def transcribed_entries(self, data):
        entries = []
        for i, row in enumerate(data.get('entries', ()), 1):
            date, end, name = str(row.get('date', '')), str(row.get('enddate') or row.get('date', '')), _text(str(row.get('name', '')))
            sex = row.get('sex')
            if (not re.fullmatch(rf'{YEAR}-\d{{2}}-\d{{2}}', date) or not re.fullmatch(rf'{YEAR}-\d{{2}}-\d{{2}}', end)
                    or end < date or not name or sex not in ('U19M', 'U19W')):
                raise ValueError(f'Belgian calendar transcription row {i} is invalid')
            entries.append(_entry(eventId=f'pdf{YEAR}-{i:03d}', name=name, date=date, enddate=end, discipline='WEG',
                                  category=str(row.get('category', '')), sexes={sex}, uci=False, road=True,
                                  place=_text(str(row.get('place', ''))), region='',
                                  sourceUrl=data['pdfUrl'], calendarUrl=self.PAGE))
        return entries

    def parse(self, body, url):
        if self.covers(url):
            self.season_pdf = self.season_document(body, url)
            data = self.transcription() if self.season_pdf else None
            if data and data.get('pdfUrl') == self.season_pdf:
                # The feed is still empty, but this exact PDF was transcribed by hand.
                return self.transcribed_entries(data), []
            return [], []
        self.feed_empty, self.season_pdf = False, None
        rows = json.loads(body)
        if not isinstance(rows, list):
            raise ValueError('Belgian Cycling calendar feed is not a list')
        entries = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            date, name, cyclist = str(row.get('date') or ''), _text(str(row.get('name') or '')), str(row.get('category_cyclist') or '')
            category = str(row.get('category_competition') or '')
            rid = str(row.get('event_id') or row.get('unique_id') or '')
            if not re.fullmatch(rf'{YEAR}-\d{{2}}-\d{{2}}', date) or not name or not re.fullmatch(r'[A-Za-z0-9]{1,40}', rid):
                continue
            sexes = {'U19M'} if cyclist == 'Mannen Junioren' else {'U19W'} if cyclist == 'Vrouwen Junioren' else set()
            entries.append(_entry(eventId=rid, name=name, date=date, discipline=str(row.get('discipline') or ''),
                                  category=category, sexes=sexes, uci=bool(re.match(r'[MW]J\b', category)),
                                  road=str(row.get('discipline') or '').upper() == 'WEG',
                                  place=_text(str(row.get('location') or '')).title(), region='',
                                  sourceUrl=self.PAGE, calendarUrl=url))
        if entries:
            return entries, []
        # No row for this season: the sheet is not live yet. Look for the season PDF.
        self.feed_empty = True
        return [], [self.PAGE]

    @staticmethod
    def new_race_class(entry, sex):
        # Interclub/national junior classes (1.14, 2.14, 1.16 junior) or UCI MJ/WJ.
        return bool(re.search(r'\b[12]\.14\b|\b1\.16\b.*\bJUNIORS?\b|\bJUNIORS?\b.*\b1\.16\b|^[MW]J\b', entry['category'], re.I))

    def needs_detail(self, entry):
        return False


class EJL:
    """Eesti Jalgratturite Liit: the season list shows no age categories.

    Road races are matched only to known U19-confirmed races; a new race is
    added only when its name lists a junior field (MJ/NJ, M/NJ).
    """
    name, country, adapter = 'EJL', 'EE', 'national-calendar-ejl-v1'
    host = 'ejl.ee'
    known_confirmed_only = True
    ITEM = re.compile(r'href="(https://ejl\.ee/voistlus/(\d{1,8}))">.*?<small>(\d{2})\.(\d{2})\.(\d{4})</small>.*?'
                      r'js-listjs-discipline">([^<]*)<.*?js-listjs-name">([^<]*)<.*?js-listjs-category">([^<]*)<', re.S)

    def seeds(self):
        return ['https://ejl.ee/voistlused/voistluskalender/']

    def covers(self, url):
        return url.rstrip('/') == 'https://ejl.ee/voistlused/voistluskalender'

    def event_page(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and bool(re.fullmatch(r'/voistlus/\d{1,8}/?', p.path))

    def parse(self, body, url):
        entries = []
        for href, rid, day, month, year, discipline, name, category in self.ITEM.findall(body):
            if int(year) != YEAR or discipline.strip() != 'MNT':
                continue
            try:
                date = dt.date(int(year), int(month), int(day)).isoformat()
            except ValueError:
                continue
            name = html.unescape(name).strip()
            entries.append(_entry(eventId=rid, name=name, date=date, discipline='MNT', category=html.unescape(category).strip(),
                                  sexes={'U19M', 'U19W'}, uci=normalized(category) == 'uci', road=True,
                                  place='', region='', sourceUrl=href, calendarUrl=url))
        return entries, []

    @staticmethod
    def new_race_class(entry, sex):
        groups = re.search(r'\(([^()]*)\)\s*$', entry['name'])
        if not groups:
            return False
        fields = {g.strip().upper() for g in groups.group(1).split(',')}
        return ('M/NJ' in fields) or ('MJ' in fields if sex == 'U19M' else 'NJ' in fields)

    def needs_detail(self, entry):
        return False


class NCF:
    """Norges Cykleforbund: sykling.no/sykkelritt/terminliste is EQ Timing's event list.

    The season comes from EQ Timing's public event API (validated NCF road
    events only; robots.txt disallows only start lists). The list has no
    classes, so each event's classes are read from its event record, cached
    and refreshed weekly: a junior class ("M Junior", "Mjr", "K Junior",
    "Kjr", or ages 17-18) makes the event a U19 race for that sex.
    """
    name, country, adapter = 'NCF', 'NO', 'national-calendar-ncf-v1'
    host = 'live.eqtiming.com'
    ORGANIZATION, ROAD = 13, 64
    classes_from_detail = True
    # Tours, fitness rides, masters cups and camps are not competitive U19 races.
    NOT_RACE_LEVELS = re.compile(r'\b(?:turritt|trimritt|mastercup|samling)\b')
    JUNIOR_CLASS = re.compile(r'^(?:m|k|menn|kvinner|herrer|damer|gutter|jenter)?\s*-?\s*(?:junior|jr|jun)\b'
                              r'|^junior\s*(?:menn|kvinner|herrer|damer|m|k)$')

    def seeds(self):
        return [f'https://{self.host}/api/Events?' + urlencode(
            {'dateFrom': f'{YEAR}-01-01T00:00:00', 'dateTo': f'{YEAR}-12-31T23:59:59', 'organizationId': self.ORGANIZATION,
             'sportIds': self.ROAD, 'take': 1000, 'dateSort': 'true', 'desc': 'false', 'onlyValidated': 'true'})]

    def covers(self, url):
        p = urlsplit(url)
        return (p.hostname, p.path.rstrip('/')) == ('sykling.no', '/sykkelritt/terminliste')

    def parse(self, body, url):
        events = json.loads(body)
        if not isinstance(events, list):
            raise ValueError('EQ Timing event list is not a list')
        entries = []
        for event in events:
            try:
                eid = int(event['Id'])
                start = dt.date.fromisoformat(str(event.get('Starttime') or event['Date'])[:10])
                end = dt.date.fromisoformat(str(event.get('EndTime') or event.get('Starttime') or event['Date'])[:10])
            except (KeyError, TypeError, ValueError):
                continue
            organization = (event.get('Organization') or {}).get('Id')
            sport = (event.get('Sport') or {}).get('Id')
            if start.year != YEAR or end < start or (end - start).days > 20 or organization != self.ORGANIZATION:
                continue
            level = str((event.get('Sportlevel') or {}).get('Name') or '')
            name = html.unescape(str(event.get('Name') or '')).strip()
            if not 2 <= len(name) <= 200 or any(c in name for c in '<>'):
                continue
            cancelled = bool((event.get('Signup') or {}).get('Cancelled'))
            entries.append(_entry(eventId=str(eid), name=name, date=start.isoformat(), enddate=end.isoformat(),
                                  discipline=str((event.get('Dicipline') or {}).get('Name') or ''), category=level,
                                  # Provisional: fetch_details replaces them with the event's junior classes.
                                  sexes={'U19M', 'U19W'}, uci=bool(re.search(r'\buci\b', normalized(level))),
                                  road=sport == self.ROAD, cancelled=cancelled,
                                  place=str((event.get('City') or {}).get('Name') or ''), region='',
                                  sourceUrl=f'https://{self.host}/api/Event/{eid}', calendarUrl=url))
        return entries, []

    def needs_detail(self, entry):
        return True

    def parse_detail(self, body, entry):
        """Junior classes of one event record; None when the record is not this event."""
        event = json.loads(body)
        if not isinstance(event, dict) or str(event.get('UID')) != str(entry['eventId']):
            return None
        sexes, names = set(), []
        for item in (event.get('Klasser') or {}).values():
            label = ' '.join(str(item.get('Navn') or '').split())
            ages = (item.get('AlderFom'), item.get('AlderTom'))
            if self.JUNIOR_CLASS.search(normalized(label)) or ages == (17, 18):
                sex = {'m': 'U19M', 'f': 'U19W', 'k': 'U19W'}.get(str(item.get('Kjonn') or '').lower())
                if sex:
                    sexes.add(sex)
                    names.append(label)
        return {'sexes': sexes, 'classes': sorted(set(names)), 'cancelled': False, 'enddate': entry['enddate']}

    def new_race_class(self, entry, sex):
        # A junior class in a competitive event (not a tour, fitness ride or masters cup).
        return not self.NOT_RACE_LEVELS.search(normalized(entry['category']))


class PZKol:
    """Polski Związek Kolarski: the road calendar (kalendarz/szosa) for junior men (J) and junior women (J K).

    The calendar page loads its list with its own search form: a POST carrying
    the page's CSRF token and session cookie (robots.txt allows everything).
    The two junior categories are asked for separately, so each row's sex is
    the category it was listed under. A row gives the event number, dates,
    name, place and rank (PP Puchar Polski, MP Polish championship, UCI,
    MS world/European championship abroad, INNE other); "ZAWODY ODWOŁANE"
    in the name marks a cancelled event. An empty answer is a season with no
    junior road events yet.
    """
    name, country, adapter = 'PZKol', 'PL', 'national-calendar-pzkol-v1'
    host, id_prefix = 'www.pzkol.pl', 'PZK'
    PAGE = 'https://www.pzkol.pl/kalendarz/szosa'
    CATEGORIES = {'7': 'U19M', '8': 'U19W'}  # the form's "J" and "J K" categories
    NOT_ROAD = re.compile(r'\b(?:gravel\w*|mtb|przelaj\w*|torow\w*|bmx)\b')
    ROW_LINK = re.compile(r'href="(https://www\.pzkol\.pl/kalendarz/(\d+),[\w-]*\.html)"')
    DATES = re.compile(r'^(\d{1,2})(?:\.(\d{1,2}))?(?:\.(\d{4}))?\s*-\s*(\d{1,2})\.(\d{1,2})\.(\d{4})$|^(\d{1,2})\.(\d{1,2})\.(\d{4})$')

    def __init__(self):
        self._session = None

    def seeds(self):
        return [f'{self.PAGE}?v=l&ctg={ctg}' for ctg in self.CATEGORIES]

    def covers(self, url):
        p = urlsplit(url)
        return (p.hostname, p.path.rstrip('/')) == (self.host, '/kalendarz/szosa')

    def fetch_page(self, fetcher, url):
        """One category's season list, asked for the way the calendar page asks for it."""
        ctg = parse_qs(urlsplit(url).query).get('ctg', [''])[0]
        if ctg not in self.CATEGORIES:
            raise ValueError('Unknown PZKol calendar category')
        if not self._session or self._session[0] is not fetcher:
            page = fetcher.get(self.PAGE, {})
            if page.get('redirectedHost'):
                raise ValueError('Calendar redirected to a different resource')
            token = re.search(r'<meta name="csrf-token" content="([^"]+)"', page['body'].decode('utf-8', errors='replace'))
            if not token:
                raise ValueError('PZKol calendar page has no search form token; layout may have changed')
            cookie = '; '.join(c.split(';', 1)[0].strip() for c in page.get('setCookie', ()) if '=' in c.split(';', 1)[0])
            self._session = (fetcher, token.group(1), cookie)
        _, token, cookie = self._session
        form = [('q', ''), ('rank', '0'), ('ctg[]', ctg), ('dates_range', ''), ('region', '0'), ('category_search', '2'),
                ('cal[]', 'PZKol'), ('cal[]', 'RZKol'), ('cal[]', 'UCI'), ('season', str(YEAR))]
        headers = {'X-CSRF-TOKEN': token, 'X-Requested-With': 'XMLHttpRequest', 'Referer': self.PAGE}
        if cookie:
            headers['Cookie'] = cookie
        return fetcher.get(f'{self.PAGE}?v=l', {}, headers=headers, data=urlencode(form).encode())

    def dates(self, text):
        m = self.DATES.match(' '.join(text.split()))
        if not m:
            return None
        try:
            if m.group(7):
                start = end = dt.date(int(m.group(9)), int(m.group(8)), int(m.group(7)))
            else:
                end = dt.date(int(m.group(6)), int(m.group(5)), int(m.group(4)))
                start = dt.date(int(m.group(3) or end.year), int(m.group(2) or end.month), int(m.group(1)))
        except ValueError:
            return None
        return (start, end) if start <= end and (end - start).days <= 20 else None

    def parse(self, body, url):
        sex = self.CATEGORIES[parse_qs(urlsplit(url).query)['ctg'][0]]
        if not body.strip():
            return [], []
        if '<table' not in body:
            raise ValueError('PZKol calendar answer is not a table; layout may have changed')
        entries = []
        for row in re.findall(r'<tr>(.*?)</tr>', body, re.S):
            cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)
            link = self.ROW_LINK.search(row)
            if len(cells) < 5 or not link:
                continue
            dates = self.dates(_text(cells[0]))
            name, rank = _text(cells[1]), _text(cells[3])
            if not dates or dates[0].year != YEAR or not 2 <= len(name) <= 300:
                continue
            title = re.search(r'title="([^"]+)"', cells[3])
            entries.append(_entry(eventId=link.group(2), name=name, date=dates[0].isoformat(), enddate=dates[1].isoformat(),
                                  discipline='Szosa', category=html.unescape(title.group(1)) if title else rank,
                                  sexes={sex}, uci=rank == 'UCI' or bool(re.search(r'\buci\b', normalized(name))),
                                  # MS: a world or European championship abroad.
                                  road=rank != 'MS' and not self.NOT_ROAD.search(normalized(name)),
                                  cancelled='odwołan' in name.lower(), place=_text(cells[2]), region=_text(cells[4]),
                                  sourceUrl=link.group(1), calendarUrl=self.PAGE))
        return entries, []

    def finalize(self, entries):
        """An event listed under both junior categories is one entry for both sexes."""
        merged = {}
        for entry in entries:
            if entry['eventId'] in merged:
                merged[entry['eventId']]['sexes'] |= entry['sexes']
            else:
                merged[entry['eventId']] = {**entry, 'sexes': set(entry['sexes'])}
        return list(merged.values())

    def new_race_class(self, entry, sex):
        # The federation lists the event under this junior category.
        return True


class CyclingAustria:
    """Cycling Austria (ÖRV): the season calendar (kalender?view=events), 20 events a page.

    A list item gives the start date, disciplines, Bundesland, the approval
    state ("Antrag eingereicht": the date is requested, not yet approved) and
    for several days the date range. The categories are on the event page,
    read for approved road events, cached and refreshed weekly: "Kategorien"
    says which junior categories take part, and once the Ausschreibung is
    out the race list ("Rennen 1", "Rennen 2" …) says with whom they race:
    juniors only, with U17 riders (youth) or with adult categories (open).
    """
    name, country, adapter = 'Cycling Austria', 'AT', 'national-calendar-cycling-austria-v1'
    host, id_prefix = 'cyclingaustria.at', 'CA'
    classes_from_detail = True
    MONTHS = {m: i for i, m in enumerate(('januar', 'februar', 'marz', 'april', 'mai', 'juni', 'juli', 'august',
                                           'september', 'oktober', 'november', 'dezember'), 1)} | {'janner': 1}
    STATES = {'Burgenland', 'Kärnten', 'Niederösterreich', 'Oberösterreich', 'Salzburg', 'Steiermark', 'Tirol',
              'Vorarlberg', 'Wien'}
    # Disciplines without licensed racing: mass rides, children's races, skills courses, gravel.
    NOT_RACING = {'Cycling 4 All', 'Unlizenziert Kinder', 'Technikparcours', 'Gravel'}
    JUNIOR = re.compile(r'\b(?:juniors?|junioren|juniorinnen|u ?19)\b')
    YOUTH = re.compile(r'\b(?:u ?1[0-7]|schuler\w*|jugend\w*|kinder|kids)\b')
    CATEGORY = re.compile(r'\b(?:men|women|herren|damen|mannlich|weiblich|u ?\d\d|elite|juniors?|junioren|amateure?|masters?)\b')

    def seeds(self):
        return [f'https://{self.host}/kalender?view=events&page=1']

    def covers(self, url):
        p = urlsplit(url)
        return (p.hostname, p.path.rstrip('/')) in ((self.host, '/kalender'), ('www.' + self.host, '/kalender'))

    def event_page(self, url):
        return False

    def date(self, day, month, year):
        try:
            return dt.date(int(year), self.MONTHS[normalized(month)], int(day))
        except (KeyError, ValueError):
            return None

    def parse(self, body, url):
        entries = []
        items = body.split('<div data-disziplin="')[1:]
        for item in items:
            head = re.match(r'([^"]*)" data-date="(\d{4}-\d{2}-\d{2})" class="([^"]*)"', item)
            eid = re.search(r'view=event&amp;id=([0-9A-F]{32})(?:"|&amp;)', item)
            name = re.search(r'<h3[^>]*>(.*?)</h3>', item, re.S)
            when = re.search(r'uk-heading-small[^>]*>(.*?)</div>', item, re.S)
            if not (head and eid and name and when):
                continue
            days = [self.date(*d) for d in re.findall(r'(\d{1,2})\.\s*([^\W\d_]+)\s+(\d{4})', _text(when.group(1)))]
            if not days or None in days or days[0].isoformat() != head.group(2):
                continue
            start, end = days[0], days[-1]
            name = _text(name.group(1))
            if start.year != YEAR or end < start or (end - start).days > 20 or not 2 <= len(name) <= 200:
                continue
            disciplines = [d.strip() for d in html.unescape(head.group(1)).split(',') if d.strip()]
            classes = html.unescape(head.group(3)).split()
            state = re.search(r'color-dot dot-list (\w+)', item)
            entries.append(_entry(eventId=eid.group(1), name=name, date=start.isoformat(), enddate=end.isoformat(),
                                  discipline=', '.join(disciplines), category=', '.join(disciplines),
                                  # Provisional: the event page's junior categories replace them.
                                  sexes={'U19M', 'U19W'}, uci=bool(re.search(r'\buci\b', normalized(name))),
                                  road='Straße' in classes and bool(set(disciplines) - self.NOT_RACING),
                                  pending=bool(state) and state.group(1) == 'antrag', cancelled=False,
                                  place='', region=next((c for c in classes if c in self.STATES), ''),
                                  sourceUrl=f'https://{self.host}/index.php?option=com_events&view=event&id={eid.group(1)}',
                                  calendarUrl=f'https://{self.host}/kalender?view=events'))
        page = int(parse_qs(urlsplit(url).query).get('page', ['1'])[0])
        more = [f'https://{self.host}/kalender?view=events&page={page + 1}'] if len(items) >= 20 else []
        return entries, more

    def needs_detail(self, entry):
        # A requested date is not used yet; its categories are read once it is approved.
        return entry['road'] and not entry.get('pending')

    def sexes_of(self, categories):
        """Junior categories among 'MEN JUNIORS, U17 männlich, WOMEN JUNIORS'."""
        out = set()
        for item in categories:
            if self.JUNIOR.search(item):
                if re.search(r'\b(?:women|damen|weiblich|juniorinnen|frauen)\b', item):
                    out.add('U19W')
                elif re.search(r'\b(?:men|herren|mannlich|manner)\b', item):
                    out.add('U19M')
        return out

    def parse_detail(self, body, entry):
        """Junior categories, and with whom they race, from one event page; None when it is not this event."""
        if entry['eventId'] not in body or '<main' not in body:
            return None
        lines = [line for line in (' '.join(html.unescape(x).split())
                                   for x in re.sub(r'<[^>]+>', '\n', body[body.find('<main'):]).split('\n')) if line]
        def categories(line):
            items = [normalized(v) for v in line.split(',') if v.strip()]
            return items if items and all(self.CATEGORY.search(v) for v in items) else None
        summary, races, place = [], [], ''
        for i, line in enumerate(lines):
            if line == 'Kategorien' and i + 1 < len(lines):
                summary = categories(lines[i + 1]) or []
            elif re.fullmatch(r'Rennen \d+', line):
                found = next((c for c in map(categories, lines[i + 1:i + 4]) if c), None)
                if found:
                    races.append(found)
            elif line == 'Start/Ziel' and i + 1 < len(lines):
                place = re.sub(r'^\d{4}\s+', '', lines[i + 1])[:100]
        sexes = self.sexes_of(summary) | {s for race in races for s in self.sexes_of(race)}
        fields = {}
        rank = {'junior': 3, 'youth': 2, 'open': 1}
        for sex in sexes:
            for race in races:
                if sex not in self.sexes_of(race):
                    continue
                others = [c for c in race if not self.JUNIOR.search(c)]
                field = ('youth' if all(self.YOUTH.search(c) for c in others) else 'open') if others else 'junior'
                if rank[field] > rank.get(fields.get(sex), 0):
                    fields[sex] = field
        names = sorted({c.upper() for c in summary + [c for race in races for c in race] if self.JUNIOR.search(c)})
        return {'sexes': sexes, 'classes': names, 'fields': fields, 'place': place, 'cancelled': False,
                'enddate': entry['enddate']}

    def new_race_class(self, entry, sex):
        return entry.get('fields', {}).get(sex) == 'junior'

    def youth_race(self, entry, sex):
        return entry.get('fields', {}).get(sex) == 'youth'

    def open_race(self, entry, sex):
        # Only the race list says juniors race with adults; the category summary alone does not.
        return entry.get('fields', {}).get(sex) == 'open'


READERS = (FCI(), RFEC(), CyclingVlaanderen(), KNWU(), SwissCycling(), BelgianCycling(), EJL(), NCF(), PZKol(),
           CyclingAustria(),
           *(SpanishRegion(*region) for region in SPANISH_REGIONS))


def covered(url, events=None):
    """The reader whose whole calendar this stored source URL is, if any.

    With `events` (from event_sources), an event page that a national reader
    listed in this run's calendar is covered too: the calendar already gives
    its date and categories, so it is not a missing reader.
    """
    for reader in READERS:
        if hasattr(reader, 'covers') and reader.covers(url):
            return reader.name
    return (events or {}).get(event_key(url))


def calendar_event_page(url):
    """The reader whose calendar already holds everything this event page shows.

    Such pages carry no structured data of their own (a re-rendered season
    table or a browser-rendered app), so reading them daily only loads the
    federation's server: Swiss Cycling denied access after ~220 such requests a day.
    """
    for reader in READERS:
        if hasattr(reader, 'event_page') and reader.event_page(url):
            return reader.name
    return None


def event_key(url):
    """Compare event URLs regardless of parameter order, case of host and trailing slash."""
    try:
        p = urlsplit(url)
    except ValueError:
        return None
    if not p.hostname:
        return None
    return (p.hostname.lower(), p.path.rstrip('/'), tuple(sorted(parse_qsl(p.query))))


def event_sources(calendars):
    """Source URL key -> reader name for every calendar entry read in this run."""
    out = {}
    for name, result in calendars.items():
        for entry in result.get('entries', ()):
            key = event_key(entry.get('sourceUrl', ''))
            if key and key[1] not in ('', '/'):
                out.setdefault(key, name)
    return out


# -------------------------------------------------------------------- fetching

def read_calendars(fetcher, readers=READERS, previous=None):
    """Fetch every calendar page (bounded) and the event pages a reader needs.

    A failed page only removes evidence; it never makes a race disappear.
    """
    previous = previous or {}
    results, review = {}, []
    for reader in readers:
        queue, seen, entries, errors, pages, unpublished = list(reader.seeds()), set(), [], [], 0, False
        while queue and pages < MAX_PAGES_PER_READER:
            url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            try:
                headers = getattr(reader, 'headers', None)
                if hasattr(reader, 'fetch_page'):
                    response = reader.fetch_page(fetcher, url)  # a calendar's own search form (PZKol)
                elif headers:
                    response = fetcher.get(url, {}, headers=headers)
                else:
                    response = fetcher.get(url, {})
                if response.get('redirectedHost'):
                    if season_redirect(url, response.get('finalUrl', '')):
                        unpublished = True  # the federation still shows the previous season
                        continue
                    raise ValueError('Calendar redirected to a different resource')
                body = response['body'].decode('utf-8', errors='replace')
                found, more = reader.parse(body, url)
            except Exception as e:  # network, decode or layout failure: report, keep going
                if str(e) == 'Non-public address' and isinstance(reader, SpanishRegion):
                    # Some regional RFEC sites redirect a missing season to "localhost".
                    unpublished = True
                    continue
                errors.append(url)
                review.append({'sourceUrl': url, 'reason': f'{reader.name} calendar page unavailable: {str(e)[:200]}',
                               'deferred': e.__class__.__name__ == 'DeferredSource'})
                continue
            pages += 1
            entries.extend(found)
            queue.extend(u for u in more if u not in seen)
        if hasattr(reader, 'finalize'):
            entries = reader.finalize(entries)
        unique = {}
        for entry in entries:
            unique.setdefault(entry['eventId'], entry)
        if not unique and not errors and hasattr(reader, 'empty_season'):
            notice = reader.empty_season()
            if notice:
                unpublished = unpublished or notice['unpublished']
                review.extend(notice['review'])
        results[reader.name] = {'reader': reader, 'entries': list(unique.values()), 'pages': pages, 'errors': errors,
                                'unpublished': unpublished and not unique}
        before = (previous.get(reader.name) or {}).get('entries', 0)
        if not unique and not errors and before >= 20:
            review.append({'sourceUrl': reader.seeds()[0], 'category': 'unsupported_or_changed',
                           'reason': f'{reader.name} calendar returned no events (previously {before}); layout may have changed'})
    return results, review


def season_redirect(url, final):
    """A season page redirected to the same calendar for an earlier season: not yet published."""
    o, f = urlsplit(url), urlsplit(final)
    if (f.hostname or '') not in (o.hostname, 'localhost'):
        return False
    years = re.findall(r'(?<!\d)20\d{2}(?!\d)', f.path + '?' + f.query)
    return bool(years) and all(int(y) < YEAR for y in years)


def fetch_details(fetcher, reader, entries, cache=None, today=None):
    """Event pages for entries whose calendar row lacks the end date or the classes.

    A reader with `classes_from_detail` (NCF) learns each entry's junior classes
    from its event record. Those are kept in `cache` (event ID -> classes and
    day read) and refreshed after CLASS_CACHE_DAYS, so a season of event
    records is spread over several days instead of fetched daily. Entries
    whose classes are not known yet carry no sex and are left for a later run.
    Returns the number of pages read, or for such a reader the updated cache.
    """
    if getattr(reader, 'classes_from_detail', False):
        return _fetch_classes(fetcher, reader, entries, dict(cache or {}), today or dt.date.today())
    needed = [e for e in entries if reader.needs_detail(e)][:MAX_DETAILS_PER_READER]
    for entry in needed:
        try:
            response = fetcher.get(entry['sourceUrl'], {})
            if response.get('redirectedHost'):
                continue
            detail = reader.parse_detail(response['body'].decode('utf-8', errors='replace'), entry)
        except Exception:
            continue
        if detail and not detail['cancelled']:
            entry['enddate'] = detail['enddate']
        elif detail:
            entry['cancelled'] = True
    return len(needed)


def _fetch_classes(fetcher, reader, entries, cache, today):
    if not entries:
        return cache  # a failed or empty calendar read keeps what is known
    def age(item):
        try:
            return (today - dt.date.fromisoformat(item['checkedOn'])).days
        except (KeyError, TypeError, ValueError):
            return 10 ** 6
    # Entries that need no event page (a requested, not yet approved date) keep their provisional categories.
    entries = [e for e in entries if reader.needs_detail(e)]
    stale = sorted((e for e in entries if age(cache.get(str(e['eventId']), {})) >= CLASS_CACHE_DAYS),
                   key=lambda e: age(cache.get(str(e['eventId']), {})), reverse=True)
    for entry in stale[:MAX_DETAILS_PER_READER]:
        try:
            response = fetcher.get(entry['sourceUrl'], {})
            if response.get('redirectedHost'):
                continue
            detail = reader.parse_detail(response['body'].decode('utf-8', errors='replace'), entry)
        except Exception:
            continue
        if detail is not None:
            cache[str(entry['eventId'])] = {'sexes': sorted(detail['sexes']), 'classes': detail['classes'][:10],
                                            'checkedOn': today.isoformat()}
            for key in ('fields', 'place'):
                if detail.get(key):
                    cache[str(entry['eventId'])][key] = detail[key]
    for entry in entries:
        known = cache.get(str(entry['eventId']))
        entry['sexes'] = set(known['sexes']) if known else set()
        entry['fields'] = dict((known or {}).get('fields', {}))
        if known and known.get('place'):
            entry['place'] = known['place']
        if known and known['classes']:
            entry['category'] = f"{entry['category']} · {', '.join(known['classes'])}"
    listed = {str(e['eventId']) for e in entries}
    return {eid: item for eid, item in cache.items() if eid in listed}


# -------------------------------------------------------------------- matching

def index_races(races):
    index = defaultdict(list)
    for race in races:
        if race.get('duplicate') or race.get('state') == 'merged' or not race.get('date'):
            continue
        for sex in race_sexes(race):
            index[(race.get('countryCode'), sex, race_key(race.get('countryCode'), race.get('name', '')))].append(race)
    return index


def id_prefix(reader):
    """Readers on one platform share its event IDs (all Spanish federations use RFEC's)."""
    return getattr(reader, 'id_prefix', None) or reader.name.upper().replace(' ', '-')


def merge_day_entries(country, entries):
    """One event listed once per day ("… DIA 1", "… DIA 2", or one name on
    consecutive days) becomes one entry spanning all its days.

    Otherwise each day is compared with the stored multi-day race on its own
    and reported as a date conflict.
    """
    groups = defaultdict(list)
    for entry in entries:
        key = (race_key(country, DAY_SUFFIX.sub('', entry['name'])), frozenset(entry['sexes']), entry['road'],
               bool(entry.get('cancelled')), bool(entry.get('pending')), bool(entry.get('uci')))
        groups[key].append(entry)
    merged = []
    for items in groups.values():
        items = sorted(items, key=lambda e: e['date'])
        numbered = all(DAY_SUFFIX.search(e['name']) for e in items) or len({normalized(e['name']) for e in items}) == 1
        consecutive = all(_days(b['date'], a['enddate'] or a['date']) in (0, 1) for a, b in zip(items, items[1:]))
        complete = all(e['enddate'] for e in items)
        if len(items) < 2 or not (numbered and consecutive and complete):
            merged.extend(items)
            continue
        first = items[0]
        name = DAY_SUFFIX.sub('', first['name']).strip(' -–') or first['name']
        merged.append({**first, 'name': name, 'enddate': max(e['enddate'] for e in items),
                       'dayEntries': [e['eventId'] for e in items]})
    return sorted(merged, key=lambda e: (e['date'], str(e['eventId'])))


def one_event(country, races):
    """Several known races that are the days of one event (same name, consecutive days)."""
    races = sorted(races, key=lambda r: r['date'])
    if len({race_key(country, r['name']) for r in races}) != 1:
        return False
    return all(_days(b['date'], a.get('enddate') or a['date']) in (0, 1) for a, b in zip(races, races[1:]))


def listed_categories(entry):
    """'3.2 · Cadete, Junior Fem.' -> {'cadete', 'junior fem'}; empty without a list."""
    _, sep, listed = (entry.get('category') or '').partition(' · ')
    return {normalized(v).strip().rstrip('.').strip() for v in listed.split(',') if v.strip()} if sep else set()


def _own_junior(sex):
    return 'junior' if sex == 'U19M' else 'junior fem'


def joins_adults(reader, entry, sex):
    """Juniors of this sex race together with adults: the reader knows from its race list, or the categories say so."""
    if hasattr(reader, 'open_race'):
        return reader.open_race(entry, sex)
    return open_field(entry)


def open_field(entry):
    """The calendar lists adult categories (elite, U23, masters, amateurs, open) next to the juniors."""
    text = normalized(' '.join([entry.get('category') or '', *entry.get('groups', ())]))
    return bool(OPEN_FIELD.search(text))


def candidates(index, reader, entry, sex):
    return index.get((reader.country, sex, race_key(reader.country, entry['name'])), [])


def plan(results, races, now, edition):
    """Turn calendar entries into evidence, new editions, review items and a report.

    `races` are current records (overlay applied, confirmed 2027 included).
    `edition` is confirmations.edition, passed in to keep imports one-way.
    """
    index = index_races(races)
    by_source2026 = defaultdict(list)
    races_2027 = [r for r in races if r['date'].startswith(f'{YEAR}-') and not r.get('duplicate')]
    for race in races_2027:
        if race.get('source2026Id'):
            by_source2026[race['source2026Id']].append(race)
    out = {'verified': [], 'proposed': [], 'newEditions': [], 'review': [], 'unmatched': [], 'stats': {}}
    added_now = set()  # editions added by an earlier reader in this run
    evidence_seen = set()  # a combined M/Ž race is matched once per junior category
    for name, result in results.items():
        reader = result['reader']
        stats = {'pages': result['pages'], 'pageErrors': len(result['errors']), 'entries': len(result['entries']),
                 'juniorRoadEntries': 0, 'matchedExisting2027': 0, 'newEditions': 0, 'leftToUciCalendar': 0,
                 'ambiguous': 0, 'outsideDateWindow': 0, 'unmatched': 0, 'cancelled': 0, 'missingEndDate': 0,
                 'notYetApproved': 0, 'newRaces': 0, 'notYetPublished': bool(result.get('unpublished'))}
        additions, unknown, combined_done = [], [], set()
        for entry in merge_day_entries(reader.country, result['entries']):
            if not entry['road'] or not entry['sexes']:
                continue
            stats['juniorRoadEntries'] += 1
            if entry.get('cancelled'):
                stats['cancelled'] += 1
                continue
            if entry.get('pending'):
                stats['notYetApproved'] += 1
                continue
            for sex in sorted(entry['sexes']):
                found = candidates(index, reader, entry, sex)
                if getattr(reader, 'known_confirmed_only', False):
                    # No category on the calendar: only a U19-confirmed race can be continued.
                    found = [r for r in found if r.get('bucket', 'confirmed') == 'confirmed']
                in_window_27 = [r for r in found if r['date'].startswith(f'{YEAR}-')
                                and abs(_days(r['date'], entry['date'])) <= WINDOW_DAYS]
                in_window_26 = [r for r in found if r['date'].startswith(f'{YEAR - 1}-')
                                and abs(_days(_anniversary(r['date']), entry['date'])) <= WINDOW_DAYS]
                linked = {r['id']: r for o in in_window_26 for r in by_source2026.get(o['id'], [])}
                existing = {r['id']: r for r in in_window_27} | linked
                same_id = same_event_id(entry, sex, reader.country, races_2027)
                if same_id:
                    # The calendar's own event number names the race, whatever it is called now
                    # ("Swiss Road Series - GP Filona", a regional championship title added).
                    existing = {same_id['id']: same_id}
                label = {'country': reader.country, 'federation': reader.name, 'eventId': entry['eventId'],
                         'name': entry['name'], 'date': entry['date'], 'sex': sex, 'category': entry['category'],
                         'sourceUrl': entry['sourceUrl']}
                if len(existing) > 1:
                    stats['ambiguous'] += 1
                    out['review'].append({'sourceUrl': entry['sourceUrl'], 'category': 'identity_conflict',
                                          'reason': f'{reader.name} calendar entry matches several 2027 races',
                                          'raceIds': sorted(existing)})
                    continue
                if existing:
                    target = next(iter(existing.values()))
                    stats['matchedExisting2027'] += 1
                    if target['id'] in added_now:
                        # Another calendar added it today; a different date needs a person.
                        if entry['enddate'] and (target['date'], target['enddate']) != (entry['date'], entry['enddate']):
                            out['review'].append({'sourceUrl': entry['sourceUrl'], 'raceId': target['id'], 'category': 'date_conflict',
                                                  'reason': f'{reader.name} calendar dates differ from another calendar; first dates kept',
                                                  'evidence': [{'sourceUrl': target['sourceUrl'], 'fields': {'date': target['date'], 'enddate': target['enddate']}},
                                                               {'sourceUrl': entry['sourceUrl'], 'fields': {'date': entry['date'], 'enddate': entry['enddate']}}]})
                        continue
                    if entry['enddate'] is None:
                        # Start date only: agreement is evidence, a different start needs a person.
                        if target['date'] != entry['date']:
                            out['review'].append({'sourceUrl': entry['sourceUrl'], 'raceId': target['id'],
                                                  'category': 'date_conflict',
                                                  'reason': f'{reader.name} calendar start date {entry["date"]} differs from {target["date"]}; existing dates retained'})
                        continue
                    fields = {'date': entry['date'], 'enddate': entry['enddate']}
                    try:
                        validate(fields, {'date': f'{YEAR}-01-01', 'enddate': f'{YEAR}-01-01'})
                    except ValueError:
                        continue
                    uci_end = target.get('enddate') or target['date']
                    if (target['id'].startswith('uci-') and (fields['date'], fields['enddate']) != (target['date'], uci_end)
                            and target['date'] <= fields['date'] and fields['enddate'] <= uci_end):
                        # A national calendar listing only part of a UCI stage race
                        # (KNWU gives the first day) agrees with the UCI dates;
                        # it is not evidence of different dates.
                        continue
                    if (target['id'], entry['sourceUrl']) in evidence_seen:
                        continue
                    evidence_seen.add((target['id'], entry['sourceUrl']))
                    out['verified'].append({'raceId': target['id'], 'fields': fields, 'sourceUrl': entry['sourceUrl']})
                    if (target['date'], target['enddate']) != (fields['date'], fields['enddate']) and not target['id'].startswith('uci-'):
                        out['proposed'].append({'raceId': target['id'], 'fields': fields, 'sourceUrl': entry['sourceUrl'],
                                                'adapter': reader.adapter,
                                                'previousFields': {k: target.get(k) for k in fields}})
                    continue
                if not in_window_26:
                    if found:
                        stats['outsideDateWindow'] += 1
                        out['unmatched'].append({**label, 'reason': 'known name, but more than six weeks from the previous edition',
                                                 'knownRaceIds': sorted(r['id'] for r in found)[:5]})
                    else:
                        unknown.append((entry, sex, label))
                    continue
                # Several classes of one event on the same day, or the separately
                # listed days of one event, are one event.
                if len({(r['date'], race_key(reader.country, r['name'])) for r in in_window_26}) == 1:
                    in_window_26 = sorted(in_window_26, key=lambda r: r['id'])[:1]
                elif len(in_window_26) > 1 and one_event(reader.country, in_window_26):
                    in_window_26 = sorted(in_window_26, key=lambda r: (r['date'], r['id']))[:1]
                if len(in_window_26) > 1:
                    # Two 2026 races under one name (a renumbered series stage): the
                    # anniversary within a week decides, when the other is clearly further.
                    gaps = sorted((abs(_days(_anniversary(r['date']), entry['date'])), r['id'], r) for r in in_window_26)
                    if gaps[0][0] <= 7 and gaps[1][0] - gaps[0][0] >= 7:
                        in_window_26 = [gaps[0][2]]
                if len(in_window_26) > 1:
                    stats['ambiguous'] += 1
                    out['review'].append({'sourceUrl': entry['sourceUrl'], 'category': 'identity_conflict',
                                          'reason': f'{reader.name} calendar entry matches several known races; no 2027 edition added',
                                          'raceIds': sorted(r['id'] for r in in_window_26), 'entry': review_entry(entry, sex)})
                    continue
                if entry['uci']:
                    stats['leftToUciCalendar'] += 1
                    continue
                if entry['enddate'] is None:
                    stats['missingEndDate'] += 1
                    continue
                original = in_window_26[0]
                if original.get('sex') == COMBINED:
                    if original['id'] in combined_done:
                        continue  # the other junior category of the same combined edition
                    # The 2027 edition covers the categories the calendar lists now.
                    both = {'U19M', 'U19W'} <= entry['sexes']
                    if both:
                        combined_done.add(original['id'])
                    original = {**original, 'sex': COMBINED if both else {'U19M': 'M', 'U19W': 'Ž'}[sex]}
                fields = {'date': entry['date'], 'enddate': entry['enddate']}
                try:
                    validate(fields, {'date': f'{YEAR}-01-01', 'enddate': f'{YEAR}-01-01'})
                except ValueError:
                    continue
                tokens = distinctive(race_key(reader.country, entry['name']))
                twins = [r for r in races_2027 if r.get('countryCode') == reader.country and sex in race_sexes(r)
                         and r['date'] == entry['date'] and tokens & distinctive(race_key(reader.country, r['name']))]
                if twins:
                    stats['ambiguous'] += 1
                    out['review'].append({'sourceUrl': entry['sourceUrl'], 'category': 'identity_conflict',
                                          'reason': f'{reader.name} calendar entry may duplicate an existing 2027 race; no edition added',
                                          'raceIds': sorted(r['id'] for r in twins), 'entry': review_entry(entry, sex)})
                    continue
                new = edition(original, fields, entry['sourceUrl'], now)
                new.update(name=entry['name'],
                           officialEventId=f'{reader.country}-{id_prefix(reader)}-{entry["eventId"]}',
                           sourceLinks=sorted({entry['sourceUrl'], entry['calendarUrl']}),
                           status='2027 dates published in the official national federation calendar.')
                if not reader.new_race_class(entry, sex) and joins_adults(reader, entry, sex):
                    new.update(openRace=1, status=OPEN_STATUS.replace('New open race', 'Open race'))
                additions.append({'newEdition': new, 'sourceUrl': entry['sourceUrl'], 'adapter': reader.adapter})
        editions = len(additions)
        additions += new_races(reader, unknown, races_2027, now, edition, stats, out)
        if len(additions) > MAX_NEW_EDITIONS_PER_READER:
            out['review'].append({'sourceUrl': reader.seeds()[0], 'category': 'safety_circuit_breaker',
                                  'reason': f'{reader.name} calendar proposed {len(additions)} new editions and races at once; none added'})
            additions, editions, stats['newRaces'] = [], 0, 0
        stats['newEditions'] = editions
        out['newEditions'].extend(additions)
        # Later readers (a region after the national federation) see these as known.
        for item in additions:
            race = item['newEdition']
            races_2027.append(race)
            added_now.add(race['id'])
            if race.get('source2026Id'):
                by_source2026[race['source2026Id']].append(race)
            for sex in race_sexes(race):
                index[(race.get('countryCode'), sex, race_key(race.get('countryCode'), race.get('name', '')))].append(race)
        out['stats'][name] = stats
    return out


def _overlaps(race, start, end):
    return race['date'] <= end and (race.get('enddate') or race['date']) >= start


def race_kind(name, fields, numbered=False):
    """Race type from the name and dates. A one-day entry is never a stage race,
    whatever its class code (Spanish regional codes starting with 2 are not stage races)."""
    if TIME_TRIAL_NAME.search(normalized(name)):
        return 'Time trial'
    if numbered or fields['date'] != fields['enddate'] or STAGE_NAME.search(normalized(name)):
        return 'Stage race'
    return 'Road race'


def same_event_id(entry, sex, country, races_2027):
    """The one 2027 race already published under this calendar event number, if any.

    Regional Spanish calendars share the RFEC numbers, so the number is compared
    within the country, for the same junior category and a date within a week.
    """
    suffix = '-' + str(entry['eventId'])
    found = [r for r in races_2027 if r.get('countryCode') == country and sex in race_sexes(r)
             and str(r.get('officialEventId', '')).endswith(suffix) and abs(_days(r['date'], entry['date'])) <= 7]
    return found[0] if len(found) == 1 else None


def review_entry(entry, sex):
    """The calendar entry behind a review item, so a reviewer sees what was held back."""
    return {'name': entry['name'], 'date': entry['date'], 'enddate': entry.get('enddate'), 'sex': sex,
            'category': entry.get('category', ''), 'eventId': entry['eventId']}


def edition_2027(race, races_2027):
    """The 2027 edition of a 2026 race that Young Peloton already lists, if any.

    Linked by source2026Id, or the same country and junior category, a date within
    WINDOW_DAYS of the anniversary and a shared distinctive name word.
    """
    sexes = race_sexes(race)
    if not sexes or not str(race.get('date', '')).startswith(f'{YEAR - 1}-'):
        return None
    tokens = distinctive(race_key(race.get('countryCode', ''), race.get('name', '')))
    linked = [r for r in races_2027 if r.get('source2026Id') == race['id']]
    if linked:
        return linked[0]
    for other in races_2027:
        if (other.get('countryCode') == race.get('countryCode') and sexes & race_sexes(other)
                and not other.get('duplicate') and str(other.get('date', '')).startswith(f'{YEAR}-')
                and abs(_days(_anniversary(race['date']), other['date'])) <= WINDOW_DAYS
                and tokens & distinctive(race_key(other.get('countryCode', ''), other.get('name', '')))):
            return other
    return None


def tidy_new_races(confirmed, now, history):
    """Correct 2027 races that calendars added before the current name rules.

    Only records created from a national calendar as new races are touched: a
    corrected type, or removal of an open race that is not a race at all
    (a non-competitive "marcha"). Returns the IDs changed.
    """
    changed = []
    for rid, race in list(confirmed.items()):
        if not race.get('status', '').startswith(('New race:', 'New open race:', 'New youth race:')):
            continue
        if race.get('openRace') and NOT_U19_NAME.search(normalized(race.get('name', ''))):
            history['changes'].append({'at': now, 'raceId': rid, 'sourceUrl': race.get('sourceUrl', ''),
                                       'adapter': 'national-calendar-tidy-v1', 'before': race, 'after': None})
            del confirmed[rid]
            changed.append(rid)
            continue
        kind = race_kind(race.get('name', ''), race, False)
        if race.get('type') in ('Road race', 'Stage race') and kind != race['type']:
            before = dict(race)
            race['type'] = kind
            history['changes'].append({'at': now, 'raceId': rid, 'sourceUrl': race.get('sourceUrl', ''),
                                       'adapter': 'national-calendar-tidy-v1', 'before': before, 'after': race})
            changed.append(rid)
    return changed


def new_races(reader, unknown, races_2027, now, edition, stats, out):
    """New 2027 races from calendar entries that match no known race at all.

    `unknown` holds (entry, sex, report label) triples. Numbered days of one
    event on consecutive days ("… DIA 1", "… DIA 2") become one race. A race is
    added only with a U19 class or name, a complete date range and no 2027
    race of the same country and sex that it could duplicate.
    """
    def report(items, reason):
        stats['unmatched'] += len(items)
        out['unmatched'].extend({**label, 'reason': reason} for _, _, label in items)

    groups = defaultdict(list)
    for item in unknown:
        entry, sex, _ = item
        groups[(sex, race_key(reader.country, DAY_SUFFIX.sub('', entry['name'])))].append(item)
    additions = []
    def youth(entry, sex):
        return bool(getattr(reader, 'youth_race', None) and reader.youth_race(entry, sex))

    for (sex, _), items in groups.items():
        # Same-day classes of one event: a junior-only field comes before a youth one.
        items.sort(key=lambda item: (item[0]['date'], youth(item[0], sex)))
        # Numbered days, or one name repeated on consecutive days, are one event.
        numbered = len(items) > 1 and (all(DAY_SUFFIX.search(entry['name']) for entry, _, _ in items) or
                                       len({normalized(entry['name']) for entry, _, _ in items}) == 1)
        consecutive = all(_days(b[0]['date'], a[0]['enddate'] or a[0]['date']) <= 1 for a, b in zip(items, items[1:]))
        if len(items) > 1 and not (numbered and consecutive):
            report(items, 'several calendar entries share this name; not added')
            continue
        first = items[0][0]
        if first['uci']:
            # The UCI junior calendar readers (men and women) own these.
            stats['leftToUciCalendar'] += 1
            continue
        open_race = False
        if NOT_U19_NAME.search(normalized(first['name'])):
            report(items, 'junior road race not in Young Peloton; class or name does not show a U19-only race')
            continue
        youth_race = youth(first, sex)
        if youth_race and getattr(reader, 'known_confirmed_only', False):
            report(items, 'junior road race not in Young Peloton; juniors race with cadets')
            continue
        if not youth_race and not reader.new_race_class(first, sex):
            # Not a U19-only class: listed only as an open race, labelled as such.
            if not joins_adults(reader, first, sex) or getattr(reader, 'known_confirmed_only', False):
                report(items, 'junior road race not in Young Peloton; class or name does not show a U19-only or open race')
                continue
            open_race = True
        if any(entry['enddate'] is None for entry, _, _ in items):
            stats['missingEndDate'] += 1
            continue
        fields = {'date': first['date'], 'enddate': max(entry['enddate'] for entry, _, _ in items)}
        try:
            validate(fields, {'date': f'{YEAR}-01-01', 'enddate': f'{YEAR}-01-01'})
        except ValueError:
            report(items, 'calendar date range is not valid; not added')
            continue
        name = DAY_SUFFIX.sub('', first['name']).strip(' -–') if numbered else first['name']
        key = race_key(reader.country, name)
        same_country = [r for r in races_2027 if r.get('countryCode') == reader.country and sex in race_sexes(r)]
        if any(race_key(reader.country, r['name']) == key for r in same_country):
            stats['matchedExisting2027'] += 1  # added on an earlier run
            continue
        tokens, place = distinctive(key), normalized(first.get('place') or '')
        twins = [r for r in same_country if _overlaps(r, fields['date'], fields['enddate']) and (
                 tokens & distinctive(race_key(reader.country, r['name'])) or (place and normalized(r.get('place') or '') == place))]
        if twins:
            stats['ambiguous'] += 1
            out['review'].append({'sourceUrl': first['sourceUrl'], 'category': 'identity_conflict',
                                  'reason': f'{reader.name} calendar race may duplicate an existing 2027 race; not added',
                                  'raceIds': sorted(r['id'] for r in twins), 'entry': review_entry(first, sex)})
            continue
        kind = race_kind(name, fields, numbered)
        official = f'{reader.country}-{id_prefix(reader)}-{first["eventId"]}'
        base = {'id': official, 'name': name, 'countryCode': reader.country,
                'country': COUNTRY_NAMES.get(reader.country, reader.country), 'sex': sex, 'type': kind,
                'place': first.get('place') or '', 'region': first.get('region') or '',
                'confirmation': 'U19 confirmed', 'lat': None, 'lon': None, 'precision': '',
                'roadUnconfirmed': 0, 'source2026Id': ''}
        new = edition(base, fields, first['sourceUrl'], now)
        new.update(officialEventId=official,
                   sourceLinks=sorted({entry['sourceUrl'] for entry, _, _ in items} | {first['calendarUrl']}),
                   status=YOUTH_STATUS if youth_race else OPEN_STATUS if open_race else
                   'New race: 2027 dates published in the official national federation calendar.')
        if open_race:
            new['openRace'] = 1
        elif youth_race:
            new['openRace'] = 2
        additions.append({'newEdition': new, 'sourceUrl': first['sourceUrl'], 'adapter': reader.adapter})
        stats['newRaces'] += 1
    return additions
