"""Season calendars that federations publish as a table without event numbers.

Greece and Cyprus publish a PDF, Lithuania a web table and Luxembourg a Google
sheet. Each reader finds the season's table from the federation's own page every
day, so a new version (the Greek one changes every few weeks) is read as soon as
it is online. A row gets a number derived from its name and categories: it stays
the same when only the date changes.

Layouts checked on 2026-12-23 against the live calendars.
"""
import datetime as dt
import hashlib
import html
import re
from urllib.parse import unquote, urljoin, urlsplit

from core import normalized
from pdf_table import cells, centre, joined, middle
from season import YEAR


def _text(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', fragment)).split())


def _day(year, month, day):
    try:
        return dt.date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


class SeasonTable:
    """Common parts: the season document link, row numbers and what to report when it cannot be read."""
    season_document = None  # the season's table found on today's page

    def number_rows(self, entries):
        """eventId from the name and categories; rows that share both also carry their date."""
        seen = {}
        for entry in entries:
            key = f"{normalized(entry['name'])}|{normalized(entry['category'])}"
            seen.setdefault(key, []).append(entry)
        for key, items in seen.items():
            for entry in items:
                text = key if len(items) == 1 else f"{key}|{entry['date']}"
                entry['eventId'] = hashlib.sha256(text.encode()).hexdigest()[:12]
        return entries

    def entry(self, **fields):
        return {'uci': False, 'road': True, 'place': '', 'region': '', 'discipline': 'road',
                'sourceUrl': self.PAGE, 'calendarUrl': self.PAGE, **fields}

    def covers(self, url):
        p, page = urlsplit(url), urlsplit(self.PAGE)
        return p.hostname == page.hostname and unquote(p.path).rstrip('/') == unquote(page.path).rstrip('/')

    def empty_season(self):
        if not self.season_document:
            return {'unpublished': True, 'review': []}
        return {'unpublished': True, 'review': [{
            'sourceUrl': self.season_document, 'category': 'pdf_2027_review',
            'reason': f'{self.name} published its {YEAR} calendar in a layout the reader does not know; '
                      'compare its junior road races with the calendar by hand.'}]}

    def needs_detail(self, entry):
        return False


class PDFSeason(SeasonTable):
    """A calendar page that links the season's PDF."""
    PDF_LINK = re.compile(r'href=["\']([^"\'<>]+\.pdf)["\'][^>]*>(.*?)</a>', re.I | re.S)

    def seeds(self):
        return [self.PAGE]

    def parse(self, body, url):
        if self.covers(url):
            self.season_document = next((urljoin(url, html.unescape(href)) for href, label in self.PDF_LINK.findall(body)
                                         if self.is_season_pdf(unquote(href), _text(label))), None)
            return [], [self.season_document] if self.season_document else []
        raise ValueError(f'{self.name} calendar is not a PDF')


# --------------------------------------------------------------------- Greece

class EOP(PDFSeason):
    """Hellenic Cycling Federation (ΕΟΠ): one PDF per season, replaced by newer versions.

    Early versions list the federation's own events with their categories in
    words ("ΕΛΙΤ Α/Γ - K19"). Later ones add every club race, with one column
    per category and an "X" where it races; those give the place too.
    """
    name, country, adapter = 'EOP', 'GR', 'national-calendar-eop-v1'
    host = 'hellenic-cycling.gr'
    PAGE = ('https://hellenic-cycling.gr/%ce%b1%ce%b3%cf%89%ce%bd%ce%b9%cf%83%cf%84%ce%b9%ce%ba%ce%bf-'
            '%ce%b7%ce%bc%ce%b5%cf%81%ce%bf%ce%bb%ce%bf%ce%b3%ce%b9%ce%bf/')
    # 28.3.2027, 3-4.4.2027, 30.4-2.5.2027
    DAYS = re.compile(r'(\d{1,2})(?:\.(\d{1,2}))?(?:-(\d{1,2}))?\.(\d{1,2})\.(\d{4})')
    DAY = re.compile(r'(\d{1,2})/(\d{1,2})/(\d{4})')
    CATEGORIES = re.compile(r'(?:women )?elit\b|[km]\d\d?\b|master\b|andres\b|gynaikes\b|cycling for\b|mathites\b')
    # "ΔΡΟΜΟΥ" is road; "ΑΤ.Χ/ΑΝΤΟΧΗΣ" time trial and road race.
    ROAD = re.compile(r'\bdromoy\b|\bgyros\b|\bantochis\b|\broad\b|\bchronometr\w*|\banavasi\b|\bcriterium\b|\btour\b|\bgp\b|\btt\b')
    NOT_ROAD = re.compile(r'\bpist[ai]s?\b|\btrack\b|\bmtb\b|\bxc\w*|\be-?xc\w*|cross|\bdownhill\b|\benduro\b|\bbmx\b|\bgranfondo\b|\bgravel\b|'
                          r'\bdexiotechnia\b')
    LOCAL = re.compile(r'\b(?:topika|perifereiaka) protathlimata\b')
    HEADERS = {'ΚΛΑΔΟΣ': 'branch', 'ΑΓΩΝΙΣΜΑ': 'event', 'ΟΝΟΜΑΣΙΑ': 'name', 'ΟΡΓΑΝΩΤΗΣ': 'organizer',
               'ΤΟΠΟΘΕΣΙΑ': 'place', 'ΠΕΡΙΦΕΡΕΙΑ': 'region', 'ΚΑΤΗΓΟΡΙΑ': 'class', 'ΕΦΗΒΩΝ': 'U19M', 'ΝΕΑΝΙΔΩΝ': 'U19W'}

    def is_season_pdf(self, href, label):
        name = normalized(href.rsplit('/', 1)[-1])
        return 'agonistiko' in name and 'programma' in name and re.search(rf'(?<!\d){YEAR}(?!\d)', name) is not None

    def parse_words(self, pages):
        columns, entries = {}, []
        for words in pages:
            found = {}
            for word in words:
                if word.text in self.HEADERS:
                    found.setdefault(self.HEADERS[word.text], centre(word))
            columns = found if {'U19M', 'U19W', 'name'} <= set(found) else columns
            entries.extend(self.full_rows(words, columns) if columns else self.short_rows(words))
        return self.number_rows(entries)

    def rows(self, words, pattern):
        """(date words, other words) of each table row."""
        row, out = None, []
        for word in words:
            if pattern.fullmatch(word.text):
                # A second date next to the first one is the last day of the same event.
                if row and not row[1] and abs(middle(word) - middle(row[0][0])) <= 2:
                    row[0].append(word)
                else:
                    row = ([word], [])
                    out.append(row)
            elif row and word.x0 > row[0][0].x0 and abs(middle(word) - middle(row[0][0])) <= 9:
                row[1].append(word)
        return out

    def short_rows(self, words):
        for (date, *_), rest in self.rows(words, self.DAYS):
            d1, m1, d2, m2, year = self.DAYS.fullmatch(date.text).groups()
            start, end = _day(year, m1 or m2, d1), _day(year, m2, d2 or d1)
            text = joined(rest).split()
            first = next((i for i in range(1, len(text)) if self.CATEGORIES.match(self.plain(' '.join(text[i:])))), None)
            if not start or not end or end < start or not first:
                continue
            name, listed = ' '.join(text[:first]), ' '.join(text[first:])
            plain = normalized(name)
            junior = bool(re.search(r'\bk19\b', self.plain(listed)))
            championship = 'protathlima' in plain
            entry = self.entry(name=re.sub(r'^\(UCI\)\s*', '', name), date=start, enddate=end, category=listed,
                               sexes={'U19M', 'U19W'} if junior else set(), uci=name.startswith('(UCI)'),
                               road=bool(self.ROAD.search(plain)) and not self.NOT_ROAD.search(plain))
            if championship:
                entry['currentPlace'] = True  # another town every year; this version does not name it
            if self.LOCAL.search(plain):
                entry['severalRaces'] = True
            yield entry

    @staticmethod
    def plain(text):
        """Category labels mix Greek and Latin letters that look alike (Κ19, K19)."""
        return normalized(text.replace('Κ', 'K'))

    def full_rows(self, words, columns):
        labels = {k: x for k, x in columns.items() if k not in ('U19M', 'U19W')}
        # The first category columns are for adults; a mark is never part of a text cell.
        last = max(labels.values())
        for dates, rest in self.rows(words, self.DAY):
            days = [_day(*reversed(self.DAY.fullmatch(d.text).groups())) for d in dates]
            rest = [w for w in rest if w.text != '*']  # a star marks a row changed since the last version
            marks = [w for w in rest if w.x0 > last and w.text in ('Χ', 'X', 'χ', 'x')]
            row = {}
            for cell in cells([w for w in rest if w.x0 <= last]):
                x = (cell[0].x0 + cell[-1].x1) / 2
                label = min(labels, key=lambda k: abs(labels[k] - x))
                row[label] = (row.get(label, '') + ' ' + joined(cell)).strip()
            sexes = {sex for sex in ('U19M', 'U19W') if any(abs(centre(w) - columns[sex]) <= 5 for w in marks)}
            if not all(days) or days[-1] < days[0] or not row.get('name'):
                continue
            event, branch, plain = (normalized(v) for v in (row.get('event', ''), row.get('branch', ''), row['name']))
            # Road (ΔΡΜ), and "cycling for all" (CFA) road events in which the U19 category has its own race.
            road = branch == 'drm' or (branch == 'cfa' and re.match(r'granfondo|chron|hillclimb|antoch', event) is not None
                                       and not self.NOT_ROAD.search(plain))
            entry = self.entry(name=row['name'], date=days[0], enddate=days[-1], category=row.get('class', ''), sexes=sexes,
                               road=road, place=row.get('place', ''), currentPlace=True,
                               discipline=row.get('event', ''))
            if re.match(r'chron', event) and 'antch' not in event:
                entry['kind'] = 'Time trial'
            yield entry

    @staticmethod
    def new_race_class(entry, sex):
        return True  # the calendar names the U19 category of the race


# --------------------------------------------------------------------- Cyprus

class CCF(PDFSeason):
    """Cyprus Cycling Federation: one bilingual PDF per season, without age categories.

    The federation's rules rank juniors (Έφηβοι, Νεάνιδες: 17 and 18 years) in the
    road cup and the championships, so a road race counts when the PDF names
    it a "Road Cup" round or a national championship that is not for U23 or U15 only.
    """
    name, country, adapter = 'CCF', 'CY', 'national-calendar-ccf-v1'
    host = 'www.cypruscycling.org'
    PAGE = 'https://www.cypruscycling.org/articles/competition-schedule'
    DATE = re.compile(r'(\d{1,2})(?:-(\d{1,2}))?/(\d{1,2})/(\d{4})')
    TYPE = re.compile(r'\bRoad (ITT|TTT|TT|Race|RR|Criterium|Circuit)\b,?')
    # The 2026 calendar called the same races by place; the names change every year.
    KNOWN = ((r'stavrovouni', 'ITT', 'Stavrovouni Road ITT Race'), (r'potamia', 'Race', 'Potamia Endurance Race'),
             (r'kornos', 'Race', 'Kornos Circuit Road Race'), (r'lythrodontas', 'Race', 'Lythrodontas Endurance Race'),
             (r'championships itt', 'ITT', 'Cyprus Championships ITT – BIKES 4 YOU'),
             (r'championships rr', 'Race', 'Cyprus Championships RR – Agrokipia'))

    def is_season_pdf(self, href, label):
        text = normalized(label)
        return 'programma' in text and re.match(rf'\D*{YEAR}\b', text) is not None

    def parse_words(self, pages):
        rows, place_column = [], self.last_column(pages)
        for words in pages:
            row = None
            for word in words:
                if self.DATE.fullmatch(word.text):
                    row = (word, [])
                    rows.append(row)
                elif row and re.fullmatch(r'[Α-ΩΪΫ]{4,}', word.text) and word.x0 < row[0].x0:
                    row = None  # a month heading starts at the left edge
                elif row:
                    row[1].append(word)
        entries = []
        for date, words in rows:
            d1, d2, month, year = self.DATE.fullmatch(date.text).groups()
            start, end = _day(year, month, d1), _day(year, month, d2 or d1)
            text = joined(w for w in words if place_column is None or w.x0 < place_column - 1)
            where = joined(w for w in words if place_column is not None and w.x0 >= place_column - 1)
            kind = self.TYPE.search(text)
            if not start or not end or end < start or not kind or not kind.start():
                continue
            name, series = text[:kind.start()].strip(), text[kind.end():].strip()
            round_ = re.search(r'\bRoad Cup #\s*\d+', series)
            national = re.search(r'\bNational Champs?\b|\bNational Championships?\b', series) and not re.search(r'\bU(?:23|15|17)\b', series)
            place = where if re.fullmatch(r'[^\W\d_][^\d/:]{2,60}', where) else ''
            entry = self.entry(name=name if len(name.split()) > 1 else f'{name} Road {kind.group(1)}' + (f' ({round_.group(0)})' if round_ else ''),
                               date=start, enddate=end, category=round_.group(0) if round_ else 'National Championship' if national else series[:80],
                               sexes={'U19M', 'U19W'} if round_ or national else set(), uci=bool(re.search(r'\bUCI\b', name)),
                               place=place, currentPlace=True, kind='Time trial' if 'TT' in kind.group(1) else 'Road race')
            known = next((race for word, type_, race in self.KNOWN
                          if type_ == kind.group(1) and re.search(word, normalized(f'{name} {place}'))), None)
            if known:
                entry['knownAs'] = known
            entries.append(entry)
        return self.number_rows(entries)

    @staticmethod
    def last_column(pages):
        """Left edge of the information column: the last position where cells of several rows start."""
        starts = {}
        for words in pages:
            for cell in cells(words):
                x = round(cell[0].x0)
                starts[x] = starts.get(x, 0) + 1
        often = [x for x, n in starts.items() if n + starts.get(x + 1, 0) + starts.get(x - 1, 0) >= 6]
        return max(often) if often else None

    @staticmethod
    def new_race_class(entry, sex):
        return True


# ------------------------------------------------------------------ Lithuania

class LDSF(SeasonTable):
    """Lithuanian Cycling Federation: a web table with discipline and age groups ("Jauniai" juniors, "Visos" all groups)."""
    name, country, adapter = 'LDSF', 'LT', 'national-calendar-ldsf-v1'
    host = 'ldsf.ldsf.lt'
    PAGE = 'https://ldsf.ldsf.lt/calendar'
    MONTHS = {m: i for i, m in enumerate(('sausis', 'vasaris', 'kovas', 'balandis', 'geguze', 'birzelis', 'liepa',
                                          'rugpjutis', 'rugsejis', 'spalis', 'lapkritis', 'gruodis'), 1)}
    # "Visos" is also used for charity rides and the like: those are not races.
    RACE = re.compile(r'\blenktyn\w*|\bgp\b|\bgrand prix\b|\btaur\w*|\bcempionat\w*|\bpirmenyb\w*|\bvelomaraton\w*|\bcup\b|\brace\b')

    def seeds(self):
        return [self.PAGE]

    def parse(self, body, url):
        entries = []
        for row in re.findall(r'<tr[^>]*>(.*?)</tr>', body, re.S | re.I):
            cols = [_text(c) for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S | re.I)]
            if len(cols) < 7 or cols[0] != str(YEAR) or normalized(cols[1]) not in self.MONTHS:
                continue
            month = self.MONTHS[normalized(cols[1])]
            days = re.fullmatch(r'(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?', cols[2])
            if not days:
                continue
            first, last = int(days.group(1)), int(days.group(2) or days.group(1))
            over = last < first  # "29-01": the event ends in the next month
            start = _day(YEAR, month, first)
            end = _day(YEAR + (over and month == 12), month % 12 + 1 if over else month, last)
            name, group, place = cols[5], cols[4], cols[6]
            groups = {normalized(g) for g in group.split('/')}
            if not start or not end or not name:
                continue
            everyone = 'visos' in groups and bool(self.RACE.search(normalized(name)))
            sexes = {'U19M', 'U19W'} if everyone else (({'U19M'} if 'jauniai' in groups else set()) |
                                                       ({'U19W'} if groups & {'jaunes', 'jauniai'} else set()))
            entries.append(self.entry(
                name=name, date=start, enddate=end, category=group, sexes=sexes,
                # "Jauniai" does not say whether the women race too: a race known for its U19 women goes on.
                confirmedOnly=set() if everyone or 'jaunes' in groups else sexes & {'U19W'},
                uci=bool(re.search(r'\buci\b', normalized(name))), pending=bool(re.search(r'\btikslin|\bpatikslin', normalized(name))),
                # The federation also lists races abroad: "Valmiera, LATVIJA".
                road=cols[3] == 'PLENTAS' and not re.search(r',\s*[^\W\d_a-z]{4,}$', place), place=place, currentPlace=True))
        return self.number_rows(entries), []

    @staticmethod
    def new_race_class(entry, sex):
        return ('jauniai' if sex == 'U19M' else 'jaunes') in {normalized(g) for g in entry['category'].split('/')}

    @staticmethod
    def open_race(entry, sex):
        return 'visos' in {normalized(g) for g in entry['category'].split('/')}


# ----------------------------------------------------------------- Luxembourg

class FSCL(SeasonTable):
    """Luxembourg cycling federation: a published Google sheet with a road tab per season ("Route 2027")."""
    name, country, adapter = 'FSCL', 'LU', 'national-calendar-fscl-v1'
    host = 'docs.google.com'
    PAGE = 'https://www.fscl.lu/infos/calendrier/'
    SHEET = 'https://docs.google.com/spreadsheets/d/1Aqqx2QcVVR0ryKnYm3oJEhq8ul2-9UZTNX_l-xoCJHI/pubhtml'
    TAB = re.compile(r'items\.push\(\{name:\s*"([^"]+)",\s*pageUrl:\s*"([^"]+)"')
    COLUMNS = ('D_DEBUT', 'D_FIN', 'NOM', 'CAT_COUR', 'CAT_EPR')

    def seeds(self):
        return [self.SHEET]

    def covers(self, url):
        return super().covers(url) or url.startswith(self.SHEET)

    def parse(self, body, url):
        if url == self.SHEET:
            self.season_document = None
            for name, link in self.TAB.findall(body):
                if normalized(name) == f'route {YEAR}':
                    link = re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m.group(1), 16)), link).replace('\\/', '/')
                    if link.startswith(self.SHEET):
                        self.season_document = link
                        return [], [link]
            return [], []
        columns, entries = None, []
        for row in re.findall(r'<tr[^>]*>(.*?)</tr>', body, re.S):
            cols = [_text(c) for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
            if set(self.COLUMNS) <= set(cols):
                columns = {name: cols.index(name) for name in self.COLUMNS}
                continue
            if not columns or len(cols) <= max(columns.values()):
                continue
            first, last, name, category, kind = (cols[columns[c]] for c in self.COLUMNS)
            start, end = self.date(first), self.date(last or first)
            if not start or not end or end < start or not name:
                continue
            groups = {g.strip() for g in normalized(category).split('/')}
            entries.append(self.entry(name=name, date=start, enddate=end, category=category,
                                      sexes={'U19M'} if groups & {'juniors', 'junior'} else set(),
                                      uci=bool(re.search(r'\b[mw]j ?\d', normalized(name))), road=kind == 'ROUTE',
                                      kind='Time trial' if re.search(r'\bclm\b', normalized(name)) else None))
        return self.number_rows(entries), []

    @staticmethod
    def date(text):
        day = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', text)
        return _day(day.group(3), day.group(2), day.group(1)) if day else None

    @staticmethod
    def new_race_class(entry, sex):
        return normalized(entry['category']) in ('junior', 'juniors')

    @staticmethod
    def open_race(entry, sex):
        return '/' in entry['category']
