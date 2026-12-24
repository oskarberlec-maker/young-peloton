"""Federation pages that list a season's races without a calendar of their own.

Sweden: the federation announces the dates of its national cup (SWE Cup) on one
page a season. Wallonia: the calendar of the FCWB, the French-speaking half of
Belgian cycling, comes from a search form.

Layouts checked on 2026-12-24 against the live pages.
"""
import html
import re
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit

from core import normalized
from federation_tables import _day, _text
from season import YEAR


# -------------------------------------------------------------------- Sweden

class SWECup:
    """Svenska Cykelförbundet: "SWE Cup landsväg <year>", one short list of dates and places.

    By the cup's rules juniors have no start of their own: Junior Men ride "Herrar B"
    with U23, elite and masters, Junior Women "Damer A" with older women. Every round
    is therefore an open race for both.
    """
    name, country, adapter = 'SWE Cup', 'SE', 'national-calendar-swe-cup-v1'
    host, id_prefix = 'scf.se', 'SWE-CUP'
    PAGE = f'https://scf.se/landsvag/swe-cup-landsvag-{YEAR}/'
    MONTHS = {m: i for i, m in enumerate(('januari', 'februari', 'mars', 'april', 'maj', 'juni', 'juli', 'augusti',
                                           'september', 'oktober', 'november', 'december'), 1)}
    _MONTH = '(' + '|'.join(MONTHS) + ')'
    _DATE = rf'(\d{{1,2}})(?:\s*{_MONTH})?(?:\s*[–-]\s*(\d{{1,2}}))?\s*{_MONTH}'
    # "27–29 augusti: Svanesund." (2027); "SWE Cup Landsväg #6: Svanesunds 3-dagars, 28–30 augusti" (2026).
    DATE_FIRST = re.compile(rf'{_DATE}\s*:\s*(?P<label>.+?)\.?', re.I)
    DATE_LAST = re.compile(rf'SWE Cup Landsväg #\d+\s*:\s*(?P<label>.+?),?\s+{_DATE}\b.*', re.I)
    # The page may give only the town; the same round had its own name in 2026.
    ROUNDS = {'kinnekulle': 'Kinnekulle Energi-loppet', 'jonkoping': 'Jönköpings linjelopp', 'vallentuna': 'Nationaldagsloppet',
              'falun': 'ByggPartnerloppet', 'svanesund': 'Svanesunds 3-dagars'}

    def seeds(self):
        return [self.PAGE]

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and re.fullmatch(r'/landsvag/swe-cup-landsvag-\d{4}/?', p.path) is not None

    def event_page(self, url):
        return urlsplit(url).path.rstrip('/') == urlsplit(self.PAGE).path.rstrip('/') and self.covers(url)  # one page for every round

    def fetch_page(self, fetcher, url):
        try:
            return fetcher.get(url, {})
        except HTTPError as error:
            if error.code == 404:
                return {'body': b'', 'finalUrl': url}  # the federation has not announced this season yet
            raise

    def parse(self, body, url):
        if not body:
            return [], []
        title = re.search(r'<h1[^>]*>(.*?)</h1>', body, re.S)
        if not title or not re.fullmatch(rf'swe cup landsvag {YEAR}', normalized(_text(title.group(1)))):
            raise ValueError(f'SWE Cup page is not the {YEAR} season')
        article = body[title.end():].split('</article>', 1)[0]
        entries = []
        for part in re.split(r'<br\s*/?>|</(?:p|li|h\d|div)>', article):
            row = _text(part)
            found = self.DATE_FIRST.fullmatch(row) or self.DATE_LAST.fullmatch(row)
            if not found:
                continue
            first, first_month, last, month = found.group(*((1, 2, 3, 4) if found.re is self.DATE_FIRST else (2, 3, 4, 5)))
            label = found.group('label').strip(' .,')
            start = _day(YEAR, self.MONTHS[normalized(first_month or month)], first)
            end = _day(YEAR, self.MONTHS[normalized(month)], last or first)
            if not start or not end or end < start or not 2 <= len(label) <= 100:
                raise ValueError(f'SWE Cup page has a round the reader does not understand: {row[:80]}')
            text = normalized(label)
            known = next((town for town in self.ROUNDS if town in text), None)
            entry = {'eventId': f'{YEAR}-{known or re.sub(r"[^a-z0-9]+", "-", text).strip("-")}', 'name': f'SWE Cup – {label}',
                     'date': start, 'enddate': end, 'discipline': 'road', 'category': 'Damer A, Herrar B', 'sexes': {'U19M', 'U19W'},
                     'uci': False, 'road': True, 'cancelled': bool(re.search(r'\binstall[dt]\b', text)), 'region': '',
                     # One word that is not the name of a race ("Lyngbyloppet") is the town.
                     'place': label if ' ' not in label and not text.endswith('loppet') else '',
                     'sourceUrl': self.PAGE, 'calendarUrl': self.PAGE}
            entries.append({**entry, 'knownAs': f'SWE Cup – {self.ROUNDS[known]}'} if known else entry)
        if not entries and re.search(rf'\d\s*{self._MONTH}\b', _text(article), re.I):
            raise ValueError('SWE Cup page has dates but no round the reader understands; layout may have changed')
        return entries, []

    def empty_season(self):
        return {'unpublished': True, 'review': []}

    def needs_detail(self, entry):
        return False

    @staticmethod
    def new_race_class(entry, sex):
        return False

    @staticmethod
    def open_race(entry, sex):
        return True


# ------------------------------------------------------------------ Wallonia

class FCWB:
    """Fédération Cycliste Wallonie-Bruxelles: the race calendar on fcwb.be.

    The search form without a month gives every coming road race. A row names the
    date, town, class and race; each class of an event is a row of its own.
    Junior classes: "U19" and "MJ …" (UCI), for women "WJ …", "Dames juniores" and
    1.16. Class 1.16 is every race for girls (U17 too), as in Flanders. The national
    calendar lists the most important of these races under the name of the town.
    """
    name, country, adapter = 'FCWB', 'BE', 'national-calendar-fcwb-v1'
    host, encoding = 'www.fcwb.be', 'cp1252'
    PAGE = 'https://www.fcwb.be/page3.asp?ClubID=563&LG=FR&PageGroupeID=54'
    same_day_same_race = True
    ROW = re.compile(r'<tr class="ListeCourse"><td>(.*?)<span class="TitreCourse">(.*?)</span>.*?[?&]CourseID=(\d+)', re.S)
    CELLS = re.compile(r'(\d\d)/(\d\d)/(\d{4}) \|(.*)\|([^|]*)')
    CANCELLED = re.compile(r'^\W*(?:annule|supprime)\w*\b')
    POSTPONED = re.compile(r'^\W*reporte\w*\b')
    MEN = re.compile(r'\bu ?19\b|\bmj\b|\bjuniors?\b')
    WOMEN = re.compile(r'\bwj\b|\bdames? (?:juniors?|juniores|jeunesse)\b|\b[12]\.16\b')
    GIRLS_TOO = re.compile(r'\b(?:jeunesse|youth)\b')
    JUNIOR_WOMEN = re.compile(r'\bwj\b|\bdames? juniore?s?\b')
    ADULTS = re.compile(r'\belites?\b|\bu ?23\b|\bmasters?\b|\btoutes\b')
    YOUTH = re.compile(r'\bu ?1[0-7]\b')
    NO_NAME = 'pas de nom pour cette epreuve'
    OFF_ROAD = re.compile(r'\bgravel\b|\bvtt\b|\bmtb\b|\bcyclo ?-?cross\b')

    def seeds(self):
        return [self.PAGE]

    def fetch_page(self, fetcher, url):
        form = {'ProvinceEpreuve': '', 'DisciplineOrganisation': 'Route', 'DateEpreuve': ''}
        return fetcher.get(url, {}, data=urlencode(form).encode())

    def _query(self, url):
        p = urlsplit(url)
        return parse_qs(p.query) if (p.hostname, p.path) == (self.host, '/page3.asp') else {}

    def covers(self, url):
        query = self._query(url)
        return query.get('PageGroupeID') == ['54'] and 'CourseID' not in query

    def event_page(self, url):
        query = self._query(url)
        return query.get('PageGroupeID') == ['54'] and 'CourseID' in query

    @classmethod
    def fields(cls, label, name):
        """{category: field} of one row: 'junior', 'youth' (with U17), 'open' (with adults) or 'known' (class 1.16)."""
        text = normalized(label)
        if cls.WOMEN.search(text):
            if cls.JUNIOR_WOMEN.search(text + ' ' + normalized(name)):
                return {'U19W': 'junior'}
            return {'U19W': 'youth' if cls.GIRLS_TOO.search(text + ' ' + normalized(name)) else 'known'}
        if cls.MEN.search(text):
            return {'U19M': 'open' if cls.ADULTS.search(text) else 'youth' if cls.YOUTH.search(text) else 'junior'}
        return {}

    def parse(self, body, url):
        if not re.search(r"name='DisciplineOrganisation'.*?<option selected>Route</option>", body, re.S):
            raise ValueError('FCWB calendar did not answer the search for road races; layout may have changed')
        entries, rows = [], self.ROW.findall(body)
        if len(rows) != body.count('class="ListeCourse"'):
            raise ValueError('FCWB calendar rows changed their layout')
        for cells, title, number in rows:
            found = self.CELLS.fullmatch(_text(cells))
            if not found:
                raise ValueError('FCWB calendar row without a date, town and class')
            day, month, year, place, label = (part.strip() for part in found.groups())
            date, listed = _day(year, month, day), _text(title)
            if not date:
                continue
            # "Annulé! - MONT DE L'ENCLUS": the note stands before the town or the name.
            cancelled, postponed = (any(note.match(normalized(v)) for v in (place, listed, label)) for note in (self.CANCELLED, self.POSTPONED))
            town, name = (re.sub(r'^\W*\w+\W*', '', v) if self.CANCELLED.match(normalized(v)) or self.POSTPONED.match(normalized(v)) else v
                          for v in (place, listed))
            if normalized(name).rstrip('. ') == self.NO_NAME:
                name = town
            if not 2 <= len(name) <= 200:
                continue
            fields = self.fields(label, name)
            entry = {'eventId': number, 'name': name, 'date': date, 'enddate': date, 'discipline': 'Route', 'category': label,
                     'sexes': set(fields), 'fields': fields, 'confirmedOnly': {sex for sex, field in fields.items() if field == 'known'},
                     'uci': bool(re.search(r'\b[mw]j ?\d', normalized(label))), 'road': not self.OFF_ROAD.search(normalized(name)),
                     'cancelled': cancelled, 'pending': postponed, 'place': town, 'currentPlace': bool(town), 'region': '',
                     'sourceUrl': f'{self.PAGE}&action=Details&CourseID={number}', 'calendarUrl': self.PAGE}
            if re.search(r'\bcourse de cotes?\b', normalized(name)):
                entry['kind'] = 'Road hill climb'
            entries.append(entry)
        return entries, []

    def empty_season(self):
        return {'unpublished': True, 'review': []}

    def needs_detail(self, entry):
        return False

    @staticmethod
    def new_race_class(entry, sex):
        return entry['fields'].get(sex) == 'junior'

    @staticmethod
    def youth_race(entry, sex):
        return entry['fields'].get(sex) == 'youth'

    @staticmethod
    def open_race(entry, sex):
        return entry['fields'].get(sex) == 'open'


FEDERATION_LISTS = (SWECup(), FCWB())
