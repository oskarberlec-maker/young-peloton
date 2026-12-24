"""Season calendars that are not on a federation's own site, or whose classes are on event pages.

Denmark: the federation (DCU) publishes its races on Sportstiming, whose public
event list holds the whole season; the classes are on each race page. Great
Britain: British Cycling denies automated access, and The British Continental,
a road racing magazine, publishes a calendar feed meant for subscription that
includes British Cycling's junior series. Hungary: the federation's calendar
gets its road races only a few weeks ahead, and organisers publish some dates
on their own sites earlier.

Layouts checked on 2026-12-24 against the live pages.
"""
import datetime as dt
import html
import json
import re
from urllib.parse import urlsplit

from core import normalized
from federation_tables import _day, _text
from season import YEAR


def _json_after(body, marker):
    """The JSON value that a page's script assigns: "var listData = {…};"."""
    start = body.index(marker) + len(marker)
    return json.JSONDecoder().raw_decode(body[start:].lstrip())[0]


class PagedClasses:
    """Readers that learn from each event page with whom the juniors race.

    `fields` gives per junior category: 'junior' a race of their own, 'youth' with
    U17 riders only, 'open' with adults, 'known' the page does not say, so the event
    only continues a race already confirmed as U19.
    """
    classes_from_detail = True

    def needs_detail(self, entry):
        return True

    def new_race_class(self, entry, sex):
        return entry.get('fields', {}).get(sex) == 'junior'

    def youth_race(self, entry, sex):
        return entry.get('fields', {}).get(sex) == 'youth'

    def open_race(self, entry, sex):
        return entry.get('fields', {}).get(sex) == 'open'


# -------------------------------------------------------------------- Denmark

class DCU(PagedClasses):
    """Danmarks Cykle Union: races are published and entered on Sportstiming.

    The event list is one page with every sport in Denmark and Sweden; its map
    data gives each event's position. DCU race pages list the licence classes
    ("A", "DA", "U19", "U19P"; P = piger, girls). Swedish pages name no junior
    class, so events in Sweden are left out.
    """
    name, country, adapter = 'DCU', 'DK', 'national-calendar-dcu-v1'
    host = 'www.sportstiming.dk'
    PAGE = 'https://www.sportstiming.dk/events'
    MONTHS = {m: i for i, m in enumerate(('januar', 'februar', 'marts', 'april', 'maj', 'juni', 'juli', 'august',
                                           'september', 'oktober', 'november', 'december'), 1)}
    # Mass rides and training camps.
    NOT_RACE = re.compile(r'motion|trningslejr|familiecykel')
    CLASS = re.compile(r'href="#distanceCollapse\d+"[^>]*>(.*?)</a>', re.S)
    HEADER = re.compile(r'class="eventpage-header-icontext">(.*?)</td>', re.S)
    DATE = re.compile(r'(\d{1,2})\. (\w+) (\d{4})')
    # Licence classes ("U19", "Elite (A,B,U19)"): mass rides group riders by age only.
    LICENCE = re.compile(r'(?:^|[(,]\s*)(?:d?[abcd]|u ?1\dp?)\s*(?=[,)]|$)|licens')
    # A class of the juniors' own: "U19", "U19P", "Bording Cup Junior Herre (U19)", "U19 Piger/Girls 2008-2009 (U19P)".
    OWN = re.compile(r'(?:[\w ]+ )?(?:junior(?:er)?|u ?19p?)(?: (?:herrer?|damer?|drenge|piger)(?:/\w+)?)?(?: \d{4}(?:-\d{4})?)?')
    JUNIOR = re.compile(r'\bjunior(?:er)?\b|\bu ?19(p)?\b')

    def seeds(self):
        return [self.PAGE]

    def covers(self, url):
        p = urlsplit(url)
        return (p.hostname, p.path.rstrip('/')) == (self.host, '/events')

    def event_page(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and re.fullmatch(r'/event/\d+/?', p.path) is not None

    @staticmethod
    def in_sweden(place):
        """East of the Sound; Bornholm is Danish. Without a position the race page's country decides."""
        lat, lon = place.get('lat'), place.get('lng')
        if not lat or not lon:
            return False
        bornholm = 14.6 < lon < 15.3 and lat < 55.4
        return not bornholm and (lon > 12.7 or lat > 57.9 or (lon > 11.7 and lat > 56.2))

    def parse(self, body, url):
        events = _json_after(body, 'var listData =')['Events']
        places = {item.get('id'): item for item in _json_after(body, 'var geo =')}
        if not isinstance(events, list):
            raise ValueError('Sportstiming event list is not a list')
        entries = []
        for event in events:
            number = re.fullmatch(r'/event/(\d+)', str(event.get('LinkEvent') or ''))
            name = ' '.join(html.unescape(str(event.get('Name') or '')).split())
            date = str(event.get('Date') or '')
            if (not number or 'Landevejscykling' not in str(event.get('EventTypeName') or '') or not 2 <= len(name) <= 200
                    or not re.fullmatch(rf'{YEAR}-\d\d-\d\d', date)):
                continue
            text = normalized(name)
            if self.NOT_RACE.search(text) or self.in_sweden(places.get(int(number.group(1)), {})):
                continue
            entry = {'eventId': number.group(1), 'name': name, 'date': date, 'enddate': None, 'discipline': 'road', 'category': 'DCU',
                     # Provisional: the race page's classes replace them.
                     'sexes': {'U19M', 'U19W'}, 'uci': False, 'road': True, 'cancelled': 'aflyst' in text,
                     'place': ' '.join(str(event.get('Location') or '').split()), 'currentPlace': True, 'region': '',
                     'sourceUrl': f'https://{self.host}/event/{number.group(1)}', 'calendarUrl': self.PAGE}
            if re.search(r'\benkeltstart\b|\btt\b', text):
                entry['kind'] = 'Time trial'
            elif re.search(r'gadelb\b|\bgade\b|\b[ck]riterium\b', text):
                entry['kind'] = 'Criterium'
            entries.append(entry)
        return entries, []

    def field(self, label):
        """{category: field} of one class: "Bording Cup Ladies (DA,DB,U19P, U23P)" is an open race for girls."""
        text = normalized(label)
        own = ' '.join(re.sub(r'\([^)]*\)', ' ', text).split())
        codes = [c for c in re.split(r'[,/ ]+', ' '.join(re.findall(r'\(([^)]*)\)', text))) if c]
        listed = [m for m in map(self.JUNIOR.fullmatch, codes) if m]
        named = self.JUNIOR.search(own)
        if not (listed or named) or not self.LICENCE.search(text):
            return {}
        if listed:
            sexes = {'U19W' if m.group(1) else 'U19M' for m in listed}
        else:
            sexes = {'U19W' if named.group(1) or re.search(r'\b(?:damer?|piger|kvinder|ladies)\b', own) else 'U19M'}
        if self.OWN.fullmatch(own):
            return dict.fromkeys(sexes, 'junior')
        others = [c for c in codes if not self.JUNIOR.fullmatch(c)]
        youth = others and all(re.fullmatch(r'u1[0-7]p?', c) for c in others)
        return dict.fromkeys(sexes, 'youth' if youth else 'open')

    def parse_detail(self, body, entry):
        """Junior classes, country and length of one race page; None when it is not this event's page."""
        header = self.HEADER.findall(body)
        days = [_day(year, self.MONTHS.get(normalized(month), 0), day)
                for day, month, year in self.DATE.findall(_text(header[0]))] if header else []
        if not days or None in days:
            return None
        country = _text(re.split(r'<br\s*/?>', header[1])[-1]) if len(header) > 1 else ''
        fields, classes = {}, []
        for label in map(_text, self.CLASS.findall(body) if country == 'Danmark' else ()):
            found = self.field(label)
            if found:
                classes.append(label)
            for sex, field in found.items():
                if fields.get(sex) != 'junior':
                    fields[sex] = field
        if fields and (days[0] != entry['date'] or days[-1] < days[0]):
            return None
        length = (dt.date.fromisoformat(days[-1]) - dt.date.fromisoformat(days[0])).days
        return {'sexes': set(fields), 'classes': classes, 'fields': fields, 'days': length + 1, 'cancelled': False, 'enddate': days[-1]}


# -------------------------------------------------------------- Great Britain

class BritishContinental(PagedClasses):
    """The British Continental's road race calendar, published as a feed to subscribe to.

    Each event names its field and grade: "Hatherleigh Junior Road Race (Open,
    National Junior Only)". Those and the national junior championships are U19
    races. Rounds of British Cycling's Junior Women series that are part of an
    adult women's race say so on their page. Every other event only continues a
    race already confirmed as U19. "Open" is the field that anybody may enter.
    """
    name, country, adapter = 'The British Continental', 'GB', 'national-calendar-british-continental-v1'
    host, id_prefix = 'stats.thebritishcontinental.co.uk', 'TBC'
    FEED = 'https://stats.thebritishcontinental.co.uk/calendar/road.ics'
    published_in = 'in the road race calendar of The British Continental'
    no_categories = True
    SUMMARY = re.compile(r'(.+) \((Open|Women)(?:, ([^()]+))?\)')
    CHAMPIONSHIP = re.compile(r'\bnational junior\b')
    SERIES = re.compile(r'Round \d+ of the Junior (?:Women|Open)')

    def seeds(self):
        return [self.FEED]

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and p.path.startswith('/calendar')

    def event_page(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and p.path.startswith('/races/')

    def parse(self, body, url):
        if 'BEGIN:VCALENDAR' not in body[:200]:
            raise ValueError('The British Continental calendar is not an iCalendar feed')
        text = re.sub(r'\r?\n[ \t]', '', body)  # long lines are folded
        entries = []
        for block in text.split('BEGIN:VEVENT')[1:]:
            event = {key: re.sub(r'\\(.)', r'\1', value.strip())
                     for key, value in re.findall(r'^([A-Z-]+)(?:;[^:\r\n]*)?:(.*)$', block, re.M)}
            number = re.match(r'race-(\d+)@', event.get('UID', ''))
            title = self.SUMMARY.fullmatch(event.get('SUMMARY', ''))
            start = re.match(r'(\d{4})(\d\d)(\d\d)', event.get('DTSTART', ''))
            after = re.match(r'(\d{4})(\d\d)(\d\d)', event.get('DTEND', ''))
            page = event.get('URL', '')
            if not (number and title and start and self.event_page(page)):
                continue
            date = _day(*start.groups())
            # The end of an all-day event is the day after its last day.
            end = after and _day(*after.groups())
            end = (dt.date.fromisoformat(end) - dt.timedelta(days=1)).isoformat() if end else date
            name, field, grade = title.group(1), title.group(2), title.group(3) or ''
            championship = bool(self.CHAMPIONSHIP.search(normalized(name)))
            junior = 'Junior' in grade or championship
            if not date or not date.startswith(f'{YEAR}-') or end < date or not 2 <= len(name) <= 200:
                continue
            if grade.startswith('UCI') and not junior:
                continue  # professional races; the UCI calendar readers own the junior ones
            entry = {'eventId': number.group(1), 'name': name, 'date': date, 'enddate': end, 'discipline': 'road',
                     'category': f'{field}, {grade}'.rstrip(', '), 'uci': False, 'road': True, 'grade': grade, 'junior': junior,
                     'sexes': {'U19W' if field == 'Women' else 'U19M'}, 'cancelled': event.get('STATUS') == 'CANCELLED',
                     'place': event.get('LOCATION', ''), 'currentPlace': championship or bool(event.get('LOCATION')), 'region': '',
                     'sourceUrl': page, 'calendarUrl': self.FEED}
            entry['fields'] = {sex: 'junior' if junior else 'known' for sex in entry['sexes']}
            entry['confirmedOnly'] = set() if junior else set(entry['sexes'])
            entries.append(entry)
        return entries, []

    def finalize(self, entries):
        """An open race without a women's race of its own also continues a known race for both."""
        women = {(e['name'], e['date']) for e in entries if 'U19W' in e['sexes']}
        out = {}
        for entry in sorted(entries, key=lambda e: int(e['eventId'])):
            key = (entry['name'], entry['date'])
            if 'U19M' in entry['sexes'] and key not in women:
                entry['sexes'] = {'U19M', 'U19W'}
                entry['fields']['U19W'] = 'known'
                entry['confirmedOnly'] = entry['confirmedOnly'] | {'U19W'}
            # The open and the women's race of one elite event are one record, as in earlier seasons.
            first = out.setdefault((*key, entry['grade']) if entry['grade'] == 'Elite' else entry['eventId'], entry)
            if first is not entry:
                first['sexes'] = first['sexes'] | entry['sexes']
                first['fields'].update(entry['fields'])
                first['confirmedOnly'] = first['confirmedOnly'] | entry['confirmedOnly']
        return list(out.values())

    def needs_detail(self, entry):
        # Junior women's rounds are part of women's races below the elite grade.
        return entry['sexes'] == {'U19W'} and not entry['junior'] and entry['grade'] != 'Elite'

    def parse_detail(self, body, entry):
        if urlsplit(entry['sourceUrl']).path not in body:
            return None
        junior = bool(self.SERIES.search(_text(body)))
        return {'sexes': {'U19W'}, 'classes': ['Junior Women Road Series'] if junior else [],
                'fields': {'U19W': 'open' if junior else 'known'}, 'cancelled': False, 'enddate': entry['enddate']}


# -------------------------------------------------------------------- Hungary

class MKSZ(PagedClasses):
    """Magyar Kerékpáros Szövetség: bringasport.hu/versenynaptar (WordPress, EventON).

    The page lists the coming races of every discipline; most road races are
    entered between February and April. Classes ("U19", "WU19") are in the
    race announcement on each event page; many of those are only a PDF, and
    then the event just continues a race already confirmed as U19.
    """
    name, country, adapter = 'MKSZ', 'HU', 'national-calendar-mksz-v1'
    host = 'bringasport.hu'
    PAGE = 'https://bringasport.hu/versenynaptar/'
    no_categories = True
    EVENT = re.compile(r'(?=<div id="event_\d+_\d+" class="eventon_list_event)')
    DATE = re.compile(r'(\d{4})-(\d{1,2})-(\d{1,2})')
    GROUP = re.compile(r'\b(?:w?u ?-?\d\d|w?elite?s? ?\d?|we|me|w?master\w*|w?senior\w*|w?hobb[iy]|felnott|amator)\b')
    AGES = re.compile(r'\b(?:19|20)\d\d\b|\d\d ?[-–] ?\d\d (?:ev|eves)\b|\bszulet')
    KINDS = ((re.compile(r'\bidofutam\b'), 'Time trial'), (re.compile(r'\bkriterium\b'), 'Criterium'), (re.compile(r'\bhegyi\b'), 'Road hill climb'),
             (re.compile(r'\bob\b|\borszagos bajnoksag\b'), 'Road race'))

    def seeds(self):
        return [self.PAGE]

    def covers(self, url):
        p = urlsplit(url)
        return (p.hostname, p.path.rstrip('/')) == (self.host, '/versenynaptar')

    def parse(self, body, url):
        if 'eventon' not in body:
            raise ValueError('MKSZ calendar has no event list')
        entries = []
        for block in self.EVENT.split(body)[1:]:
            number = re.match(r'<div id="event_(\d+)_', block).group(1)
            meta = {key: re.search(rf"""<meta itemprop=['"]{key}['"] content="([^"]*)\"""", block) for key in ('startDate', 'endDate', 'eventStatus')}
            page = re.search(r"""<a itemprop=['"]url['"]\s+href=['"](https://bringasport\.hu/verseny/[^'"]+)['"]""", block)
            title = re.search(r"""class=['"][^'"]*evcal_event_title[^'"]*['"][^>]*>(.*?)</span>""", block, re.S)
            classes = re.search(r'class="desc_trig ([^"]*)"', block)
            days = [self.DATE.match(meta[key].group(1)) if meta[key] else None for key in ('startDate', 'endDate')]
            if not (page and title and classes and all(days)):
                continue
            start, end = (_day(*day.groups()) for day in days)
            name, types = _text(title.group(1)), set(classes.group(1).split())
            if not start or not end or end < start or not start.startswith(f'{YEAR}-') or not 2 <= len(name) <= 200:
                continue
            where = re.search(r'itemprop="location".*?<span itemprop="name">(.*?)</span>', block, re.S)
            status = meta['eventStatus'].group(1) if meta['eventStatus'] else ''
            entry = {'eventId': number, 'name': name, 'date': start, 'enddate': end, 'discipline': 'road',
                     'uci': any(re.match(r'evo_uci\b', t) for t in types),
                     'category': ', '.join(sorted(t.removeprefix('evo_') for t in types if t.startswith('evo_'))),
                     # Provisional: the race announcement's classes replace them.
                     'sexes': {'U19M', 'U19W'}, 'road': 'evo_orszagut' in types, 'cancelled': status.endswith('EventCancelled'),
                     'pending': status.endswith('EventPostponed'), 'place': _text(where.group(1)) if where else '',
                     'currentPlace': bool(where), 'region': '', 'sourceUrl': page.group(1), 'calendarUrl': self.PAGE}
            kind = next((kind for pattern, kind in self.KINDS if pattern.search(normalized(name))), None)
            entries.append({**entry, 'kind': kind} if kind else entry)
        return entries, []

    def parse_detail(self, body, entry):
        """With whom the juniors race, from the race announcement; None when it is not this event's page."""
        text = re.search(rf'id="event_{entry["eventId"]}_.*?eventon_full_description(.*?)(?:evo_metarow_|</body>)', body, re.S)
        if not text:
            return None if f'event_{entry["eventId"]}_' not in body else self.no_classes(entry)
        rows = [normalized(_text(part).replace('–', '-')) for part in re.split(r'</?(?:p|li|td|tr|div|br|h\d|ul|ol)\b[^>]*>', text.group(1))]
        rows = [row for row in rows if row]
        fields, rank = {}, {'junior': 3, 'youth': 2, 'open': 1, 'known': 0}
        for i, row in enumerate(rows):
            groups = {re.sub(r'[ -]', '', g) for g in self.GROUP.findall(row)}
            for sex, own in (('U19M', 'u19'), ('U19W', 'wu19')):
                if own not in groups:
                    continue
                following = rows[i + 1] if i + 1 < len(rows) else ''
                others = groups - {'u19', 'wu19'}
                if self.AGES.search(row) or re.match(r'\d\d ?[-–] ?\d\d\b', following):
                    field = 'known'  # explains the age group, not a race
                elif any(re.fullmatch(r'w?u1[1-5]', g) for g in others):
                    field = 'known'  # the classes of the event in one line; children never race with juniors
                elif others:
                    field = 'youth' if all(re.fullmatch(r'w?u1\d', g) for g in others) else 'open'
                else:
                    field = 'junior' if len(row) <= 60 else 'known'  # a start of their own, not a sentence about them
                if rank[field] >= rank[fields.get(sex, 'known')]:
                    fields[sex] = field
        if not fields:
            return self.no_classes(entry)
        return {'sexes': set(fields), 'classes': [c for sex, c in (('U19M', 'U19'), ('U19W', 'WU19')) if sex in fields],
                'fields': fields, 'cancelled': False, 'enddate': entry['enddate']}

    @staticmethod
    def no_classes(entry):
        return {'sexes': {'U19M', 'U19W'}, 'classes': [], 'fields': {'U19M': 'known', 'U19W': 'known'}, 'cancelled': False,
                'enddate': entry['enddate']}


class OrganizerPage:
    """The official site of one known race whose title gives the dates: "7. Tour de Mátra | 2027. július 2-4."."""
    known_confirmed_only, no_categories = True, True
    published_in = 'on the official website of the organiser'
    HUNGARIAN = {m: i for i, m in enumerate(('januar', 'februar', 'marcius', 'aprilis', 'majus', 'junius', 'julius', 'augusztus',
                                              'szeptember', 'oktober', 'november', 'december'), 1)}

    def __init__(self, race, country, page):
        self.race, self.country, self.PAGE = race, country, page
        self.name = f'{race} (organiser)'
        self.key = normalized(race).replace(' ', '-')
        self.id_prefix = 'ORGANISER'
        self.host = urlsplit(page).hostname
        self.adapter = f'national-calendar-organiser-{self.key}-v1'

    def seeds(self):
        return [self.PAGE]

    def covers(self, url):
        p, page = urlsplit(url), urlsplit(self.PAGE)
        return (p.hostname, p.path.rstrip('/')) == (page.hostname, page.path.rstrip('/'))

    def parse(self, body, url):
        title = re.search(r'<meta property="og:title" content="([^"]*)"', body)
        text = normalized(html.unescape(title.group(1))) if title else ''
        if normalized(self.race) not in text:
            raise ValueError(f'{self.race} page does not name the race in its title')
        dates = re.search(rf'\b{YEAR}\. (\w+) (\d{{1,2}})(?:-(\d{{1,2}}))?\.', text)
        if not dates:
            return [], []  # still the previous edition
        month = self.HUNGARIAN.get(dates.group(1), 0)
        start, end = _day(YEAR, month, dates.group(2)), _day(YEAR, month, dates.group(3) or dates.group(2))
        if not start or not end or end < start:
            raise ValueError(f'{self.race} page has a date the reader does not know')
        return [{'eventId': self.key, 'name': self.race, 'date': start, 'enddate': end, 'discipline': 'road', 'category': '',
                 'sexes': {'U19M', 'U19W'}, 'uci': False, 'road': True, 'cancelled': False, 'place': '', 'region': '',
                 'sourceUrl': self.PAGE, 'calendarUrl': self.PAGE}], []

    def empty_season(self):
        return {'unpublished': True, 'review': []}

    def needs_detail(self, entry):
        return False

    @staticmethod
    def new_race_class(entry, sex):
        return False


EVENT_LISTS = (DCU(), BritishContinental(), MKSZ(), OrganizerPage('Tour de Mátra', 'HU', 'https://tourdematra.hu/'))
