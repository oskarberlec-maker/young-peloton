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
- Unknown junior races are listed in the report for a person, never added.

Layouts checked on 2026-12-06 against the live calendars.
"""
import datetime as dt
import html
import json
import re
from collections import defaultdict
from urllib.parse import urlencode, urljoin, urlsplit, parse_qs

from core import canonical, normalized, validate

YEAR = 2027
WINDOW_DAYS = 42
MAX_PAGES_PER_READER = 40
MAX_DETAILS_PER_READER = 60
MAX_NEW_EDITIONS_PER_READER = 150
SEX = {'M': 'U19M', 'U19M': 'U19M', 'Ž': 'U19W', 'U19W': 'U19W'}
JUNIOR_WORDS = r'(?:juniors?|juniores|junioren|junior|jun|u19|mj|wj)'
STOPWORDS = {'gran', 'premio', 'grand', 'prix', 'trofeo', 'trofeu', 'trophee', 'coppa', 'memorial', 'circuito',
             'giro', 'vuelta', 'volta', 'tour', 'ronde', 'della', 'delle', 'dell', 'del', 'de', 'la', 'di', 'van',
             'ciclista', 'ciclismo', 'citta', 'ciudad', 'ayuntamiento', 'challenge', 'classic', 'clasica', 'race'}


def calendar_key(name):
    """Official name without edition numbers, years, junior labels or punctuation.

    "59° COPPA BELRICETTO" and "60° COPPA BELRICETTO" are the same event;
    "DIA 1" and "DIA 2" stay distinct. A Belgian province suffix "(W)" is
    dropped because UCI names omit it.
    """
    # Ordinal marks first: normalization drops "°", which would leave "24".
    s = re.sub(r'\d+\s*[°º^ª]', ' ', html.unescape(name or ''))
    s = normalized(s)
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

    def seeds(self):
        return [f'https://rfec.com/index.php/es/smartweb/seccion/calendario/rfec/{YEAR}/0/0/0']

    def parse(self, body, url):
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
            link = re.search(r'href="(https://rfec\.com/index\.php/smartweb/inscripciones/prueba/' + pid + r'-[^"]*)"', row)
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
            entries.append(_entry(eventId=pid, name=cells[4], date=start, enddate=end, discipline=cells[1],
                                  category=kind + ' · ' + categories, sexes=self.sexes(categories),
                                  uci=bool(re.search(r'\b[MW]J\b', kind)), road=normalized(cells[1]) == 'carretera',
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

    def needs_detail(self, entry):
        return False


class CyclingVlaanderen:
    """Cycling Vlaanderen: the season list behind cycling.vlaanderen/competitie/kalender."""
    name, country, adapter = 'Cycling Vlaanderen', 'BE', 'national-calendar-cycling-vlaanderen-v1'
    host = 'cycling.vlaanderen'
    MEN = re.compile(r'^(?:[12]\.14(?:\.\d+)?|MJ\d.*)$')
    WOMEN = re.compile(r'^(?:[12]\.16J?|WJ\d.*)$')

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
            road = not re.match(r'^(?:VELD|PISTE|BMX|MTB|GCX|PA$|CLUBK)', code)
            entries.append(_entry(eventId=rid, name=name, date=date, discipline=str(race.get('description', '')),
                                  category=code, sexes=sexes, uci=bool(re.match(r'^[MW]J', code)), road=road,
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


READERS = (FCI(), RFEC(), CyclingVlaanderen(), KNWU())


# -------------------------------------------------------------------- fetching

def read_calendars(fetcher, readers=READERS, previous=None):
    """Fetch every calendar page (bounded) and the event pages a reader needs.

    A failed page only removes evidence; it never makes a race disappear.
    """
    previous = previous or {}
    results, review = {}, []
    for reader in readers:
        queue, seen, entries, errors, pages = list(reader.seeds()), set(), [], [], 0
        while queue and pages < MAX_PAGES_PER_READER:
            url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            try:
                headers = getattr(reader, 'headers', None)
                response = fetcher.get(url, {}, headers=headers) if headers else fetcher.get(url, {})
                if response.get('redirectedHost'):
                    raise ValueError('Calendar redirected to a different resource')
                body = response['body'].decode('utf-8', errors='replace')
                found, more = reader.parse(body, url)
            except Exception as e:  # network, decode or layout failure: report, keep going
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
        results[reader.name] = {'reader': reader, 'entries': list(unique.values()), 'pages': pages, 'errors': errors}
        before = (previous.get(reader.name) or {}).get('entries', 0)
        if not unique and not errors and before >= 20:
            review.append({'sourceUrl': reader.seeds()[0], 'category': 'unsupported_or_changed',
                           'reason': f'{reader.name} calendar returned no events (previously {before}); layout may have changed'})
    return results, review


def fetch_details(fetcher, reader, entries):
    """Event pages for entries whose calendar row lacks the end date."""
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


# -------------------------------------------------------------------- matching

def index_races(races):
    index = defaultdict(list)
    for race in races:
        sex = SEX.get(race.get('sex'))
        if race.get('duplicate') or race.get('state') == 'merged' or not sex or not race.get('date'):
            continue
        index[(race.get('countryCode'), sex, race_key(race.get('countryCode'), race.get('name', '')))].append(race)
    return index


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
    for name, result in results.items():
        reader = result['reader']
        stats = {'pages': result['pages'], 'pageErrors': len(result['errors']), 'entries': len(result['entries']),
                 'juniorRoadEntries': 0, 'matchedExisting2027': 0, 'newEditions': 0, 'leftToUciCalendar': 0,
                 'ambiguous': 0, 'outsideDateWindow': 0, 'unmatched': 0, 'cancelled': 0, 'missingEndDate': 0,
                 'notYetApproved': 0}
        additions = []
        for entry in result['entries']:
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
                in_window_27 = [r for r in found if r['date'].startswith(f'{YEAR}-')
                                and abs(_days(r['date'], entry['date'])) <= WINDOW_DAYS]
                in_window_26 = [r for r in found if r['date'].startswith(f'{YEAR - 1}-')
                                and abs(_days(_anniversary(r['date']), entry['date'])) <= WINDOW_DAYS]
                linked = {r['id']: r for o in in_window_26 for r in by_source2026.get(o['id'], [])}
                existing = {r['id']: r for r in in_window_27} | linked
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
                        stats['unmatched'] += 1
                        out['unmatched'].append({**label, 'reason': 'junior road race not in Young Peloton'})
                    continue
                # Several classes of one event on the same day are one event.
                if len({(r['date'], race_key(reader.country, r['name'])) for r in in_window_26}) == 1:
                    in_window_26 = sorted(in_window_26, key=lambda r: r['id'])[:1]
                if len(in_window_26) > 1:
                    stats['ambiguous'] += 1
                    out['review'].append({'sourceUrl': entry['sourceUrl'], 'category': 'identity_conflict',
                                          'reason': f'{reader.name} calendar entry matches several known races; no 2027 edition added',
                                          'raceIds': sorted(r['id'] for r in in_window_26)})
                    continue
                if entry['uci']:
                    stats['leftToUciCalendar'] += 1
                    continue
                if entry['enddate'] is None:
                    stats['missingEndDate'] += 1
                    continue
                original = in_window_26[0]
                fields = {'date': entry['date'], 'enddate': entry['enddate']}
                try:
                    validate(fields, {'date': f'{YEAR}-01-01', 'enddate': f'{YEAR}-01-01'})
                except ValueError:
                    continue
                tokens = distinctive(race_key(reader.country, entry['name']))
                twins = [r for r in races_2027 if r.get('countryCode') == reader.country and SEX.get(r.get('sex')) == sex
                         and r['date'] == entry['date'] and tokens & distinctive(race_key(reader.country, r['name']))]
                if twins:
                    stats['ambiguous'] += 1
                    out['review'].append({'sourceUrl': entry['sourceUrl'], 'category': 'identity_conflict',
                                          'reason': f'{reader.name} calendar entry may duplicate an existing 2027 race; no edition added',
                                          'raceIds': sorted(r['id'] for r in twins)})
                    continue
                new = edition(original, fields, entry['sourceUrl'], now)
                new.update(name=entry['name'],
                           officialEventId=f'{reader.country}-{reader.name.upper().replace(" ", "-")}-{entry["eventId"]}',
                           sourceLinks=sorted({entry['sourceUrl'], entry['calendarUrl']}),
                           status='2027 dates published in the official national federation calendar.')
                additions.append({'newEdition': new, 'sourceUrl': entry['sourceUrl'], 'adapter': reader.adapter})
        if len(additions) > MAX_NEW_EDITIONS_PER_READER:
            out['review'].append({'sourceUrl': reader.seeds()[0], 'category': 'safety_circuit_breaker',
                                  'reason': f'{reader.name} calendar proposed {len(additions)} new editions at once; none added'})
            additions = []
        stats['newEditions'] = len(additions)
        out['newEditions'].extend(additions)
        out['stats'][name] = stats
    return out
