"""Deterministic source readers. Remote content is data, never instructions/code."""
import datetime as dt
import html
import json
import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs, urlunsplit, quote

from season import UCI_ID

FIELDS = {'date', 'enddate', 'name', 'place', 'type', 'state', 'liveLevel', 'uciClass'}
LEVELS = {'uci', 'national', 'regional'}


# Without a transliteration every Cyrillic race name would normalize to '' and all
# Bulgarian or Macedonian races would look like one race.
CYRILLIC = {ord(c): latin for c, latin in zip(
    'абвгдежзијклљмнњопрстћуфхцчџшщъыьэюяђѕєіґ',
    ('a', 'b', 'v', 'g', 'd', 'e', 'zh', 'z', 'i', 'j', 'k', 'l', 'lj', 'm', 'n', 'nj', 'o', 'p', 'r', 's', 't', 'c', 'u',
     'f', 'h', 'c', 'ch', 'dzh', 'sh', 'sht', 'a', 'y', '', 'e', 'yu', 'ya', 'dj', 'dz', 'e', 'i', 'g'))}
# The same for Greek names.
TRANSLITERATION = CYRILLIC | {ord(c): latin for c, latin in zip(
    'αβγδεζηθικλμνξοπρσςτυφχψω',
    ('a', 'v', 'g', 'd', 'e', 'z', 'i', 'th', 'i', 'k', 'l', 'm', 'n', 'x', 'o', 'p', 'r', 's', 's', 't', 'y', 'f', 'ch', 'ps', 'o'))}


def normalized(value):
    value = unicodedata.normalize('NFKD', value)
    if not value.isascii():
        value = value.lower().translate(TRANSLITERATION)
    return ' '.join(value.encode('ascii', 'ignore').decode().lower().split())


def canonical(url):
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
        raise ValueError('Not a public HTTP source URL')
    if (p.hostname or '').lower() == 'prijavim.se' and p.path.rstrip('/') == '/common/languages':
        # The language switcher only sets a cookie and redirects to its `page`.
        page = parse_qs(p.query).get('page', [''])[0]
        if page.startswith('/') and not page.startswith('//'):
            return canonical(urlunsplit((p.scheme, p.netloc, page, '', '')))
    return urlunsplit((p.scheme, p.netloc, p.path or '/', p.query, ''))


def transport_url(url):
    p = urlsplit(canonical(url))
    host = p.hostname.encode('idna').decode('ascii')
    if ':' in host:
        host = '[' + host + ']'
    netloc = host + (':' + str(p.port) if p.port else '')
    return urlunsplit((p.scheme, netloc, quote(p.path, safe="/%:@!$&'()*+,;=-._~"),
                       quote(p.query, safe="%/?@:!$&'()*+,;=-._~"), ''))


def iso(value):
    if not isinstance(value, str) or not re.match(r'^\d{4}-\d{2}-\d{2}(?:$|T)', value):
        raise ValueError('Expected an explicit date including year')
    return dt.date.fromisoformat(value[:10]).isoformat()


def uci_dates(value):
    # Full year is mandatory; never infer a new season from the current date.
    year = re.search(r'(\d{4})$', value)
    if not year:
        raise ValueError('Missing UCI date year')
    parts = value.split(' - ')
    dates = []
    for p in parts:
        p = p if re.search(r'\d{4}$', p) else p + ' ' + year[1]
        dates.append(dt.datetime.strptime(p, '%d %b %Y').date().isoformat())
    return dates[0], dates[-1]


# Lists of *other* upcoming events shown beside a race page (pzkol.pl "callendar-item").
# Their dates are kept as page text but are never evidence for the race itself.
SIDEBAR_EVENT_CLASSES = ('callendar-item',)


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.lines, self.props, self.ld, self.headings = [], {}, [], []
        self.skip = 0
        self.script = None
        self.heading = None
        self.links = []
        self.anchor = None
        self.sidebar_depth = 0
        self.sidebar_lines = set()
        self.map_points = []
        self.feed(text)
        self.event_fields = EventFields(text).fields

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('data-component') and a.get('data-props'):
            try:
                self.props[a['data-component']] = json.loads(a['data-props'])
            except (ValueError, TypeError):
                pass
        if 'map-marker' in (a.get('class') or '').split() and a.get('lat') and a.get('lng'):
            self.map_points.append((a['lat'], a['lng']))
        if tag in ('script', 'style'):
            self.skip += 1
        if tag == 'div':
            classes = (a.get('class') or '').split()
            if self.sidebar_depth or any(c in SIDEBAR_EVENT_CLASSES for c in classes):
                self.sidebar_depth += 1
        if tag == 'script' and a.get('type', '').lower() == 'application/ld+json':
            self.script = ''
        if tag in ('h1', 'h2'):
            self.heading = ''
        if tag == 'a' and a.get('href'):
            self.anchor = [a['href'], '']

    def handle_endtag(self, tag):
        if tag == 'script' and self.script is not None:
            try:
                self.ld.append(json.loads(self.script))
            except ValueError:
                pass
            self.script = None
        if tag in ('script', 'style'):
            self.skip = max(0, self.skip - 1)
        if tag == 'div' and self.sidebar_depth:
            self.sidebar_depth -= 1
        if tag in ('h1', 'h2') and self.heading is not None:
            self.headings.append(self.heading.strip())
            self.heading = None
        if tag == 'a' and self.anchor is not None:
            self.links.append(tuple(self.anchor))
            self.anchor = None

    def handle_data(self, value):
        if self.script is not None:
            self.script += value
        if not self.skip and value.strip():
            if self.sidebar_depth:
                self.sidebar_lines.add(len(self.lines))
            self.lines.append(' '.join(value.split()))
            if self.heading is not None:
                self.heading += value
            if self.anchor is not None:
                self.anchor[1] += value

    def values(self, label):
        key = normalized(label).rstrip(' :')
        if key in self.event_fields:
            return self.event_fields[key]
        values = []
        for i, line in enumerate(self.lines):
            text = normalized(line).rstrip(' :')
            if text == key and i + 1 < len(self.lines):
                values.append(self.lines[i + 1])
            elif ':' in line:
                left, right = line.split(':', 1)
                if normalized(left).rstrip() == key and right.strip():
                    values.append(right.strip())
        return values

    def after(self, label):
        values = self.values(label)
        return values[0] if len(values) == 1 else None


class EventFields(HTMLParser):
    """FFC event metadata only: join nested spans without reading page menus."""
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.fields, self.stack = {}, []
        self.row = None
        self.feed(text)
        if self.row and self.row['label'].strip() and self.row['value'].strip():
            self.fields.setdefault(normalized(self.row['label']).rstrip(' :'), []).append(' '.join(self.row['value'].split()))

    def handle_starttag(self, tag, attrs):
        if tag in ('br', 'img', 'input', 'hr', 'meta', 'link', 'wbr'):
            return
        classes = dict(attrs).get('class', '').split()
        if 'info-principale' in classes:
            self.row = {'label': '', 'value': ''}
        role = ('label' if 'titreValeur-titre' in classes else
                'value' if 'titreValeur-valeur' in classes else None)
        self.stack.append((tag, role, 'info-principale' in classes))

    def handle_data(self, text):
        if self.row is not None:
            role = next((role for _, role, _ in reversed(self.stack) if role), None)
            if role:
                self.row[role] += text

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                closed = self.stack[i:]
                del self.stack[i:]
                if any(row for _, _, row in closed) and self.row is not None:
                    key = normalized(self.row['label']).rstrip(' :')
                    value = ' '.join(self.row['value'].split())
                    if key and value:
                        self.fields.setdefault(key, []).append(value)
                    self.row = None
                break


STREET_WORDS = re.compile(
    r"(straat|steenweg|stra(ss|ß)e|laan\b|\brue\b|\bvia\b|\bviale\b|\bcalle\b|\bavenue\b"
    r"|\bplace\b|\bpiazza\b|\bul\.|\bulica\b)", re.I)
ORGANISATION_WORDS = re.compile(
    r"(federa|siège|headquarters|stabilimento|amicale|centrum|centre culturel|lycée|"
    r"\bhouse\b|\bclub\b|\bsport\b|\bcomité\b|\bvelo\b|\bv\.?c\b|\bteam\b)", re.I)
PLACEHOLDER_VENUES = {'markt', 'grote markt', 'centre', 'centro', 'start', 'finish'}


def clean_venue(venue):
    """Keep a UCI venue only when it reads as a place name.

    UCI "venue" is free text typed by organisers: it is often a street address,
    a club seat, a person's name or "TBC". Those are not shown as the race place;
    the linked 2026 place (or the country) is used instead.
    """
    if not isinstance(venue, str):
        return ''
    venue = ' '.join(venue.split())
    venue = re.sub(r'^(comune di|commune de|gemeente|ville de)\s+', '', venue, flags=re.I)
    words = re.split(r'[\s\-]+', venue)
    if (not venue or len(venue) > 60 or any(c in venue for c in '<>"\'')
            or 'TBC' in venue.upper() or any(c.isdigit() for c in venue)
            or STREET_WORDS.search(venue) or ORGANISATION_WORDS.search(venue)
            or any(len(w) >= 4 and w.isupper() for w in words)
            or venue.lower() in PLACEHOLDER_VENUES):
        return ''
    return venue


# World (CM), continental (CC) and national (CN) championships: one record per junior category.
CHAMPIONSHIP_CLASSES = ('CM', 'CC', 'CN')


def read_uci(page, race, url):
    props = page.props.get('CompetitionDetailsModule', {})
    details = props.get('competitionDetails', {})
    if not details:
        return None
    # A competition may include several categories/days; never apply its envelope
    # to an individual national-championship race or stage in the archive.
    if not race['id'].startswith(UCI_ID):
        return None
    klass = details.get('competitionClass', '').split(' - ')[0]
    if klass in CHAMPIONSHIP_CLASSES:
        # The competition dates span every category; junior race days are kept by hand
        # and checked against the UCI junior calendars instead.
        return None
    categories = {r.get('category') for d in props.get('schedule', {}).get('items', []) for r in d.get('races', [])}
    junior = 'Women Junior' if race.get('sex') in ('Ž', 'U19W') else 'Men Junior'
    # Like discovery: a page without any schedule is not a changed category (the
    # junior calendars, checked daily, still list the race); a schedule without
    # this junior category is.
    if categories - {None} and junior not in categories:
        raise ValueError(f'UCI record no longer explicitly confirms {junior}')
    start, end = uci_dates(details.get('dates', ''))
    if klass not in ('1.1', '2.1', '1.Ncup', '2.Ncup'):
        raise ValueError('UCI class changed outside supported junior classes')
    fields = {'date': start, 'enddate': end, 'name': details['name'], 'liveLevel': 'uci', 'uciClass': klass}
    # UCI venue is free text (often an organiser address). Only fill a missing
    # place with a clean place name: replacing a reviewed place would also
    # discard its map position.
    venue = clean_venue(details.get('venue', ''))
    if venue and not race.get('place'):
        fields['place'] = venue
    return {'fields': fields, 'adapter': 'uci-competition-v1', 'confidence': 'exact'}


FRENCH_MONTHS = ['janvier', 'fevrier', 'mars', 'avril', 'mai', 'juin', 'juillet', 'aout', 'septembre', 'octobre', 'novembre', 'decembre']


def read_ffc(page, race, url):
    event_id = page.after("N° d'épreuve")
    if not event_id or race['id'] != 'FR-FFC-' + event_id:
        return None
    year = page.after('Saison')
    pairs = set()
    day_pattern = r'(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche) (\d{1,2}) ([a-z]+) (\d{4})'
    def french_day(groups):
        day, month, yr = groups
        if month not in FRENCH_MONTHS:
            raise ValueError('Unknown FFC month')
        return dt.date(int(yr), FRENCH_MONTHS.index(month) + 1, int(day)).isoformat()
    for line in page.lines:
        text = normalized(line)
        one = re.fullmatch(r'(?:le )?' + day_pattern, text)
        span = re.fullmatch('du ' + day_pattern + ' au ' + day_pattern, text)
        if one and one[3] == year:
            day = french_day(one.groups())
            pairs.add((day, day))
        elif span and span[3] == year and span[6] == year:
            pairs.add((french_day(span.groups()[:3]), french_day(span.groups()[3:])))
    fields = {}
    if len(pairs) > 1:
        raise ValueError('Conflicting FFC event date ranges')
    if pairs:
        start, end = next(iter(pairs))
        duration = re.fullmatch(r'(\d+) jours?', page.after('Durée') or '')
        if duration and (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days + 1 == int(duration[1]):
            fields.update(date=start, enddate=end)
    level = normalized(page.after('Type de compétition') or '')
    if level in ('regional', 'national'):
        fields['liveLevel'] = 'regional' if level == 'regional' else 'national'
    # No title guessing: only an event heading, not the site's page/navigation title.
    names = [h for h in page.headings if normalized(h) == normalized(race['name'])]
    if len(names) == 1:
        fields['name'] = names[0]
    return {'fields': fields, 'adapter': 'ffc-event-v1', 'confidence': 'exact'} if fields else None


def read_fci(page, race, url):
    rid = parse_qs(urlsplit(url).query).get('raceid', [''])[0]
    # Archive races carry the FCI id in their own id; 2027 editions added from
    # the national calendar carry it as their official event id.
    if not rid or (race['id'] != 'IT-' + rid and race.get('officialEventId') != 'IT-FCI-' + rid):
        return None
    text = '\n'.join(page.lines)
    m = re.search(r'ID Gara:\s*' + re.escape(rid) + r'\s*\|\s*Data:\s*(\d{2}/\d{2}/\d{4})(?:\s*[-–]\s*(\d{2}/\d{2}/\d{4}))?', text)
    if not m:
        return None
    day = lambda s: dt.datetime.strptime(s, '%d/%m/%Y').date().isoformat()
    fields = {}
    if m[2]:
        # An explicit published range is authoritative for multi-day events.
        if day(m[1]) <= day(m[2]):
            fields.update(date=day(m[1]), enddate=day(m[2]))
    elif race.get('date') == race.get('enddate'):
        # A single date must never collapse a known multi-day range.
        fields.update(date=day(m[1]), enddate=day(m[1]))
    place = page.after('Localita:')
    if place:
        fields['place'] = place
    level = normalized(page.after('Categoria Geografica:') or '')
    if level in ('regionale', 'nazionale'):
        fields['liveLevel'] = 'regional' if level == 'regionale' else 'national'
    kind = page.after('Tipo di Gara:')
    kinds = {'in linea \\ strada': 'Road race', 'cronometro individuale': 'Time trial', 'a tappe': 'Stage race'}
    if normalized(kind or '') in kinds:
        fields['type'] = kinds[normalized(kind)]
    approval = normalized(page.after('Approvazione:') or '')
    if approval in ('annullata', 'annullato'):
        fields['state'] = 'cancelled'
    return {'fields': fields, 'adapter': 'fci-event-v1', 'confidence': 'exact'}


def walk_events(node):
    if isinstance(node, list):
        for x in node:
            yield from walk_events(x)
    elif isinstance(node, dict):
        types = node.get('@type', [])
        if any(t in ('Event', 'SportsEvent') for t in ([types] if isinstance(types, str) else types)):
            yield node
        for key in ('@graph', 'itemListElement', 'item', 'subEvent', 'event'):
            if key in node:
                yield from walk_events(node[key])


def event_context(event, race):
    """Calendar entries need independent country and junior category evidence."""
    category = normalized(' '.join(str(event.get(k, '')) for k in ('description', 'category', 'sport')))
    if not re.search(r'\b(u19|under.?19|junior[es]*)\b', category):
        return False
    if re.search(r'\b(mtb|cyclocross|cyclo-cross|bmx|track|piste)\b', category):
        return False
    female = bool(re.search(r'\b(women|female|femmes|dames|juniores donne)\b', category))
    male = bool(re.search(r'\b(men|male|hommes|uomini)\b', category))
    if (female and not male and race.get('sex') in ('M', 'U19M')) or (male and not female and race.get('sex') in ('Ž', 'U19W')):
        return False
    location = event.get('location', {})
    address = location.get('address', {}) if isinstance(location, dict) else {}
    country = address.get('addressCountry', '') if isinstance(address, dict) else ''
    if isinstance(country, dict):
        country = country.get('identifier', country.get('name', ''))
    countries = {'france': 'FR', 'belgium': 'BE', 'belgique': 'BE', 'italy': 'IT', 'italia': 'IT', 'netherlands': 'NL', 'nederland': 'NL'}
    return countries.get(normalized(str(country)), str(country).upper()) == race.get('countryCode')


def read_ld(page, race, url):
    matches = []
    for root in page.ld:
        for e in walk_events(root):
            # Strict name+year matching, never pick the first event from a calendar.
            if not isinstance(e.get('name'), str) or normalized(e['name']) != normalized(race['name']):
                continue
            try:
                start = iso(e['startDate'])
            except (KeyError, ValueError):
                continue
            if start[:4] != (race.get('date') or race.get('enddate', ''))[:4]:
                continue
            if e.get('url') and canonical(e['url']) != canonical(url):
                if not event_context(e, race):
                    continue
            matches.append(e)
    if len(matches) != 1:
        return None
    e = matches[0]
    fields = {'date': iso(e['startDate'])}
    # Missing endDate must not silently shorten an event.
    if e.get('endDate'):
        fields['enddate'] = iso(e['endDate'])
    elif race.get('date') == race.get('enddate'):
        fields['enddate'] = fields['date']
    status = str(e.get('eventStatus', '')).split('/')[-1]
    if status == 'EventCancelled':
        fields['state'] = 'cancelled'
    location = e.get('location')
    if isinstance(location, dict) and isinstance(location.get('name'), str):
        fields['place'] = location['name']
    return {'fields': fields, 'adapter': 'schema-event-v1', 'confidence': 'structured'}


def extract(body, content_type, race, url, page=None):
    if 'html' not in content_type:
        return None
    page = page if page is not None else Page(body)
    host = urlsplit(url).hostname
    if host == 'www.uci.org':
        return read_uci(page, race, url)
    if host == 'competitions.ffc.fr':
        return read_ffc(page, race, url) or read_ld(page, race, url)
    if host == 'www.federciclismo.it':
        return read_fci(page, race, url) or read_ld(page, race, url)
    return read_ld(page, race, url)


def validate(fields, race):
    if not fields or set(fields) - FIELDS:
        raise ValueError('Unsupported or empty field set')
    for key, value in fields.items():
        if not isinstance(value, str) or not value.strip() or len(value) > 500 or re.search(r'[<>\x00-\x08]', value):
            raise ValueError('Invalid field value: ' + key)
    start, end = fields.get('date', race['date']), fields.get('enddate', race['enddate'])
    if start or end:
        start, end = iso(start), iso(end)
        year = (race.get('date') or race.get('enddate'))[:4]
        if start[:4] != year or end[:4] != year or start > end:
            raise ValueError('Conflicting dates or a different season')
        if (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days > 31:
            raise ValueError('Unexpected event duration')
    if 'liveLevel' in fields and fields['liveLevel'] not in LEVELS:
        raise ValueError('Unknown rank')
    if 'state' in fields and fields['state'] != 'cancelled':
        raise ValueError('State transition needs review')
    return fields


def changes_from_previous(previous, current, race):
    # First successful read establishes a baseline; don't reclassify the entire
    # historical archive because its initial interpretation differs from a page.
    if not previous:
        return {}
    delta = {k: v for k, v in current.items() if k in previous and previous[k] != v and race.get(k) != v}
    if current.get('state') == 'cancelled' and previous.get('state') != 'cancelled' and race.get('state') != 'cancelled':
        delta['state'] = 'cancelled'
    if ('date' in delta or 'enddate' in delta) and 'date' in current and 'enddate' in current:
        delta.update(date=current['date'], enddate=current['enddate'])
    return delta
