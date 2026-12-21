"""Official FFC calendar discovery using event-scoped fields, not page-wide years."""
import datetime as dt
from html.parser import HTMLParser
import re
from urllib.parse import urljoin, urlsplit, urlencode
from core import normalized, canonical
from ffc_categories import junior_code
from season import YEAR

FFC = 'https://competitions.ffc.fr'


def calendar_seeds():
    # The public FFC form supports at most 14 days; 365 silently becomes one day.
    day = dt.date(YEAR, 1, 1)
    while day.year == YEAR:
        yield FFC + '/calendrier/?' + urlencode({'discipline': '1', 'debut': day.strftime('%d/%m/%Y'), 'nbjours': 14})
        day += dt.timedelta(days=14)


class FFCCalendar(HTMLParser):
    """Capture each event anchor independently to avoid mixing adjacent rows."""
    fields = {'organisation-titre-libelle': 'name', 'organisation-titre-discipline': 'discipline',
              'organisation-titre-jours': 'dates'}

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.entries, self.current, self.stack = [], None, []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get('class', '').split()
        if tag == 'a' and 'organisation-titre' in classes:
            self.current = {'url': attrs.get('href', '')}
            self.stack = []
        if self.current is not None and tag not in ('br', 'img', 'input', 'hr', 'meta', 'link'):
            self.stack.append((tag, next((self.fields[c] for c in classes if c in self.fields), None)))

    def handle_data(self, text):
        if self.current is not None:
            for _, key in self.stack:
                if key:
                    self.current[key] = self.current.get(key, '') + text

    def handle_endtag(self, tag):
        if self.current is None:
            return
        if tag == 'a':
            self.entries.append({k: ' '.join(v.split()) for k, v in self.current.items()})
            self.current, self.stack = None, []
        else:
            for i in range(len(self.stack)-1, -1, -1):
                if self.stack[i][0] == tag:
                    del self.stack[i:]
                    break


def ffc_calendar_empty(page, url):
    """The FFC search window explicitly lists no event (checked 2026-11-27).

    Both the zero counter and the empty-state message are required, so a
    layout change falls back to review instead of silently reading as empty.
    """
    parts = urlsplit(url)
    if parts.hostname != 'competitions.ffc.fr' or parts.path.rstrip('/') != '/calendrier':
        return False
    if getattr(page, 'ffc_calendar', None):
        return False
    lines = [normalized(line) for line in page.lines]
    return (any(re.fullmatch(r'0 competitions? du .+ au .+', line) for line in lines)
            and 'aucune competition a la date selectionnee' in lines)


def calendar_links(page, source_url, known_names):
    """Follow explicit road entries of the season; the detail must independently confirm."""
    if urlsplit(source_url).hostname != 'competitions.ffc.fr':
        return []
    result = []
    for event in getattr(page, 'ffc_calendar', []):
        if normalized(event.get('discipline', '')) != 'route':
            continue
        # URL season can say 2027 even for a cyclocross race in November 2026.
        dates = re.findall(r'\b\d{2}/\d{2}/(\d{4})\b', event.get('dates', ''))
        if not dates or set(dates) != {str(YEAR)}:
            continue
        try:
            url = canonical(urljoin(source_url, event['url']))
        except ValueError:
            continue
        if urlsplit(url).hostname != 'competitions.ffc.fr' or not re.fullmatch(rf'/calendrier/competition/{YEAR}/[A-Za-z0-9-]+/[^/]+/?', urlsplit(url).path):
            continue
        for race in known_names.get(normalized(event.get('name', '')), []):
            if race.get('countryCode') == 'FR' and not race.get('duplicate') and race.get('state') != 'merged':
                result.append((url, race['id']))
    return list(dict.fromkeys(result))


def federation_category(page, race, url):
    """Read event fields, excluding menus, related races and social media feeds."""
    host = urlsplit(url).hostname
    if host == 'www.federciclismo.it':
        category = ' '.join(page.after(k) or '' for k in ('Categoria:', 'Categorie Ammesse:'))
        discipline = page.after('Tipo di Gara:') or ''
        return 'IT', category + ' ' + discipline
    if host == 'competitions.ffc.fr':
        # In the FFC detail header the discipline and date directly precede the title.
        heading_index = next((i for i, line in enumerate(page.lines) if normalized(line) == normalized(race['name'])), None)
        if heading_index is not None:
            header = [normalized(line) for line in page.lines[max(0, heading_index-3):heading_index]]
            if any(value in ('piste', 'cyclo-cross', 'vtt - cross country', 'bmx race', 'gravel') for value in header):
                return 'FR', ''
        code = page.after('Code épreuve') or ''
        category = ' '.join(page.after(k) or '' for k in ('Catégorie', 'Catégories'))
        classification = junior_code(code)
        if classification:
            category += ' U19 ' + ('men' if classification[0] == 'U19M' else 'women')
        # U19 is explicit category evidence; a generic name such as Junior Tour is not.
        for heading in page.headings:
            if normalized(heading) == normalized(race['name']) and re.search(r'\bu19\b', normalized(heading)):
                category += ' ' + heading
        # Standalone category labels occur in older detail layouts.
        category += ' ' + ' '.join(line for line in page.lines if re.fullmatch(r'U19(?: H| F| H/F)?', line))
        return 'FR', category
    return None, ''


def has_2027_dates(page):
    """A year in navigation/copyright is not race date evidence."""
    return has_year_dates(page, YEAR)


# Headings of lists of *other* events under a race page (tedbirvar.az "Digər tədbirlər").
OTHER_EVENTS_HEADINGS = {normalized(h) for h in ('Digər tədbirlər', 'Other events', 'Related events', 'Similar events',
                                                    'More events')}


def _year_date_pattern(year):
    year = re.escape(str(year))
    return re.compile(r'\b' + year + r'-\d{2}-\d{2}\b|\b\d{1,2}[/.]\d{1,2}[/.]' + year +
                      r'\b|\b\d{1,2}\s+[A-Za-zÀ-ÿ]+\s+' + year + r'\b')


def _evidence_text(page):
    import json
    sidebar = set(getattr(page, 'sidebar_lines', set()))
    for i, line in enumerate(page.lines):
        if normalized(line).strip(' :') in OTHER_EVENTS_HEADINGS:
            sidebar.update(range(i, len(page.lines)))
            break
    lines = [line for i, line in enumerate(page.lines) if i not in sidebar]
    return '\n'.join(lines) + '\n' + json.dumps(page.ld) + '\n' + json.dumps(page.props)


def has_year_dates(page, year):
    """Detect date-shaped evidence, never a bare footer/copyright year."""
    return bool(_year_date_pattern(year).search(_evidence_text(page)))


def year_date_strings(page, year, limit=30):
    """The distinct date strings of `year` a page shows, as a fingerprint of what it says."""
    found = sorted({normalized(m.group(0)) for m in _year_date_pattern(year).finditer(_evidence_text(page))})
    return found[:limit]


def calendar_date_evidence(page, source_url):
    evidence = {}
    for event in getattr(page, 'ffc_calendar', []):
        if normalized(event.get('discipline', '')) != 'route':
            continue
        text = event.get('dates', '')
        one = re.fullmatch(rf'Le (\d{{2}}/\d{{2}}/{YEAR})', text)
        span = re.fullmatch(rf'Du (\d{{2}}/\d{{2}}/{YEAR}) au (\d{{2}}/\d{{2}}/{YEAR})', text)
        if not one and not span:
            continue
        try:
            dates = [dt.datetime.strptime(value, '%d/%m/%Y').date().isoformat() for value in (span.groups() if span else (one[1], one[1]))]
            if dates[0] > dates[1]:
                continue
            url = canonical(urljoin(source_url, event['url']))
        except ValueError:
            continue
        if urlsplit(url).hostname == 'competitions.ffc.fr':
            evidence.setdefault(url, []).append(dates)
    return evidence
