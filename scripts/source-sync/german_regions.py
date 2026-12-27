"""Road calendars of the German regional federations.

The national calendar (rad-net.de) does not allow automated reading. These
federations publish their own on their own site, and robots.txt allows it:
Nordrhein-Westfalen as a PDF, Sachsen and Mecklenburg-Vorpommern as a web list.
(Niedersachsen uses an events plugin: `LowerSaxony` in national_calendars.py.)

None of them gives age categories, so a row only continues a race already
confirmed as U19, and a date the federation still calls provisional is not
used. Layouts checked on 2026-12-27 against the live calendars.
"""
import datetime as dt
import re
from urllib.parse import unquote, urljoin

from core import normalized
from federation_tables import PDFSeason, SeasonTable, _text
from pdf_table import joined, middle
from season import YEAR

DAY = re.compile(r'(\d{2})\.(\d{2})\.(\d{4})')
# A series of evening races ("20.02. - 11.04.", "29.03. - 04.09.") is one row: its race days are not known.
LONGEST_RACE_DAYS = 10
CANCELLED = re.compile(r'\b(?:abgesagt|absage|entfallt|fallt aus|ausgefallen)\b')
# "Termin bisher nur angelegt", "Vorläufiger Termin", "vorbehaltlich Zustimmung …": not a confirmed date.
PROVISIONAL = re.compile(r'\b(?:nur angelegt|vorlaufig\w*|vorbehaltlich|voraussichtlich|angefragt|geplant|in planung)\b')

REGIONAL_CALENDAR = 'in the official calendar of the regional federation'  # the note on the website


def german(text):
    """Without ß and umlauts: "Straße" -> "strasse", "Vorläufiger" -> "vorlaufiger"."""
    return normalized((text or '').replace('\xad', '').replace('ß', 'ss'))


def dates(text):
    """(first day, last day) of "27.03.2027 bis 28.03.2027" or "2027-03-27 2027-03-28", or None."""
    try:
        days = [dt.date.fromisoformat(day) for day in DAY.sub(r'\3-\2-\1', text).split() if re.fullmatch(r'[\d-]{10}', day)]
    except ValueError:
        return None
    if not days or days[0].year != YEAR or not 0 <= (days[-1] - days[0]).days < LONGEST_RACE_DAYS:
        return None
    return days[0].isoformat(), days[-1].isoformat()


class Regional:
    """What the regional calendars have in common."""
    country = 'DE'
    known_confirmed_only, no_categories = True, True
    published_in = REGIONAL_CALENDAR
    moves_in_town = True  # a town's race under its full name on another date of the season

    def row(self, days, name, place='', note='', **fields):
        note = german(note)
        # Without a place in the calendar the race keeps the one of its last edition.
        return self.entry(name=name, date=days[0], enddate=days[1], category='', sexes={'U19M', 'U19W'}, place=place,
                          currentPlace=bool(place), pending=bool(PROVISIONAL.search(note)),
                          cancelled=bool(CANCELLED.search(f'{note} {german(name)}')), **fields)

    @staticmethod
    def new_race_class(entry, sex):
        return False


class NRW(Regional, PDFSeason):
    """Radsportverband Nordrhein-Westfalen: "Terminkalender Straße", a PDF replaced by newer versions.

    Next to it is a "Terminliste" of expected dates, which says itself that it
    does not replace the calendar; it is not read.
    """
    name, adapter = 'NRW', 'national-calendar-nrw-v1'
    host = 'radsportverband-nrw.de'
    PAGE = 'https://radsportverband-nrw.de/olympische-sportarten/informationen/generalausschreibungen-und-reglements/'
    COLUMNS = {'Bemerkung': 'note', 'Veranstaltungstitel': 'name', 'Ausrichter': 'organiser', 'Ort': 'place'}

    def is_season_pdf(self, href, label):
        return re.search(rf'terminkalender-stra(?:ss|ß)e-{YEAR}\b', unquote(href).lower()) is not None

    def parse_words(self, pages):
        entries, columns = [], {}
        for words in pages:
            # The left edge of each column heading; the page number line and the legend are outside the rows.
            columns = {self.COLUMNS[w.text]: w.x0 for w in words if w.text in self.COLUMNS} or columns
            if set(columns) != set(self.COLUMNS.values()):
                continue
            for first in (w for w in words if DAY.fullmatch(w.text)):
                line = sorted((w for w in words if abs(middle(w) - middle(first)) <= 3), key=lambda w: w.x0)
                if first is not line[0]:
                    continue  # the last day of a row
                edges = sorted(columns.items(), key=lambda c: c[1]) + [('', 10 ** 6)]
                cell = {key: joined(w for w in line if left - 2 <= w.x0 < right - 2)
                        for (key, left), (_, right) in zip(edges, edges[1:])}
                days = dates(joined(w for w in line if w.x0 < columns['note'] - 2))
                if days and 2 <= len(cell['name']) <= 200:
                    entries.append(self.row(days, cell['name'], cell['place'], cell['note'], sourceUrl=self.PAGE))
        return self.number_rows(entries)


class Saxony(Regional, SeasonTable):
    """Sächsischer Radfahrer-Bund: the table of competitions on its events page.

    "Vorläufiger Termin" becomes "Ausgeschrieben" once the race is announced;
    only then does the date count.
    """
    name, adapter = 'SRB', 'national-calendar-srb-sachsen-v1'
    host = 's-r-b.de'
    PAGE = 'https://s-r-b.de/wettkaempfe-und-events/'
    ROW = re.compile(r'<tr data-discipline="([^"]*)"[^>]*>(.*?)</tr>', re.S)
    CELL = re.compile(r'<td[^>]*data-label="([^"]*)"[^>]*>(.*?)</td>', re.S)

    def seeds(self):
        return [self.PAGE]

    def parse(self, body, url):
        entries = []
        rows = self.ROW.findall(body)
        if not rows:
            raise ValueError('Sächsischer Radfahrer-Bund events page has no table')
        for discipline, row in rows:
            cell = {label: _text(value) for label, value in self.CELL.findall(row)}
            days, name = dates(cell.get('Datum', '')), cell.get('Veranstaltung', '')
            if not days or not 2 <= len(name) <= 200:
                continue
            status = german(cell.get('Status'))
            announced = status == 'ausgeschrieben' or CANCELLED.search(status)
            entries.append(self.row(days, name, cell.get('Ort', ''), status if announced else 'vorlaufig',
                                    discipline=discipline, road=german(discipline).startswith('str')))
        return self.number_rows(entries), []


class MecklenburgVorpommern(Regional, SeasonTable):
    """Radsportverband Mecklenburg-Vorpommern: its events list, with the national championships.

    Every kind of event is on one page. The preview names a category only
    sometimes and never a place.
    """
    name, adapter = 'RSV MV', 'national-calendar-rsv-mv-v1'
    host = 'www.radsport-mv.de'
    PAGE = 'https://www.radsport-mv.de/veranstaltungen/index.php'
    DATE = re.compile(r'<time datetime="(\d{4}-\d{2}-\d{2})">')
    TITLE = re.compile(r'class="event-title"[^>]*>\s*<a href="(/veranstaltungen/(\d+)/[^"]+)">(.*?)</a>', re.S)
    PREVIEW = re.compile(r'class="vorschau">(.*?)</span>', re.S)
    NOT_ROAD = re.compile(r'\b(?:radball\w*|cross\w*|cyclocross|querfeldein\w*|mtb|bmx|gravel|bahn|omnium|athletik\w*|radpolo|kunstrad\w*)\b')
    CHAMPIONSHIP = re.compile(r'^dm strasse(?: und bundessichtung u ?17)?$')  # not "DM Straße Masters"

    def seeds(self):
        return [self.PAGE]

    def parse(self, body, url):
        entries, events = [], body.split('event-entry-div has-separator')[1:]
        if not events:
            raise ValueError('RSV MV events page has no events')
        for part in events:
            days, link, note = dates(' '.join(self.DATE.findall(part))), self.TITLE.search(part), self.PREVIEW.search(part)
            name = _text(link.group(3)) if link else ''
            if not days or not 2 <= len(name) <= 200:
                continue
            entry = self.row(days, name, note=_text(note.group(1)) if note else '', eventId=link.group(2),
                             sourceUrl=urljoin(self.PAGE, link.group(1).strip()), road=not self.NOT_ROAD.search(german(name)))
            if self.CHAMPIONSHIP.match(german(name)):
                # Every year in another town, and not only a race for the under-17s.
                entry.update(name='Deutsche Meisterschaft Straße', currentPlace=True)
            entries.append(entry)
        return entries, []


GERMAN_REGIONS = (NRW(), Saxony(), MecklenburgVorpommern())
