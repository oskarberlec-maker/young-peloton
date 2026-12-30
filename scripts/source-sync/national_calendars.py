"""Read whole national federation calendars for the target season.

Individual source pages belong to one season: the next edition of a race gets
a new federation record that no stored link points to. The national calendar
lists those records. Each reader turns one calendar into entries with the
federation's own event ID, name, dates, discipline and categories; `plan`
then matches them to races Young Peloton already knows.

Rules, deliberately conservative:
- Only road entries with an explicit U19 category of the matching sex count.
- A calendar entry matches a known race only by country, sex and the official
  name without edition numbers/years, and within six weeks of the previous
  edition's anniversary (further only for a full name with one clear earlier
  edition). Several candidates are a review item.
- A published race follows its own event number to another date. A cancelled
  or withdrawn entry is handled by `calendar_changes`.
- An existing edition of the season gets the calendar dates as independent evidence;
  conflicting official dates are held for review by `conflicts.reconcile`.
- A known earlier race without an edition this season gets one, unless the entry is a UCI
  class (the UCI calendar reader owns those) or might duplicate another
  race on the same day.
- A junior road race Young Peloton does not know at all becomes a new
  race only when the calendar class (or, where the class is shared with
  other ages, the name) leaves no doubt that it is a U19 road event, it has
  a complete date range and it cannot duplicate a race of the season. Numbered days
  of one event ("DIA 1", "DIA 2") become one race. Everything else is listed
  in the report for a person.

Layouts checked on 2026-12-06 against the live calendars.
"""
import datetime as dt
import hashlib
import html
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit, parse_qs, parse_qsl

from calendar_changes import missing_races
from core import canonical, normalized, validate
from event_lists import EVENT_LISTS, PagedClasses
from federation_lists import FEDERATION_LISTS
from german_regions import CANCELLED, GERMAN_REGIONS, PROVISIONAL, REGIONAL_CALENDAR, german
from federation_tables import CCF, EOP, FSCL, LDSF
from pdf_evidence import run_pdftotext
from pdf_table import parse_words, pdf_markup
from season import PAST_YEARS, YEAR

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
                 'PL': 'Poljska', 'AT': 'Avstrija', 'PT': 'Portugalska', 'IE': 'Irska', 'GB': 'Združeno kraljestvo',
                 'DE': 'Nemčija', 'RO': 'Romunija', 'BG': 'Bolgarija', 'SI': 'Slovenija', 'HR': 'Hrvaška',
                 'MK': 'Severna Makedonija', 'GR': 'Grčija', 'CY': 'Ciper', 'LT': 'Litva', 'LU': 'Luksemburg',
                 'DK': 'Danska', 'HU': 'Madžarska', 'SE': 'Švedska'}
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
                f'{YEAR} dates published in the official national federation calendar.')
OPEN_STATUS = ('New open race: juniors race together with riders of other categories, every licensed rider can enter; '
               f'{YEAR} dates published in the official national federation calendar.')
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
JUNIOR_WORDS = r'(?:juniors?|juniores|junioren|junior|jun|u19|sub19|mj|wj)'
# A national championship over several days is not a stage race.
CHAMPIONSHIP_NAME = re.compile(r'\bcampeonatos? naciona(?:l|is)\b|\bnational tt and road race championships?\b|'
                               r'\bpanellinio protathlima dromoy\b|\borszaguti ob\b|\bdeutsche meisterschaft stra\w*|'
                               r'\beesti (?:ja balti )?meistrivoistlused\b')
CHAMPIONSHIP_STATUS = (f'National championship: {YEAR} dates of the whole event published in the official national federation calendar; '
                       'the day of the junior race is not published yet.')
PUBLISHED_IN = 'in the official national federation calendar'


def status_text(reader, text):
    """A calendar that is not the federation's own is named in the note on the website (`published_in`)."""
    return text.replace(PUBLISHED_IN, getattr(reader, 'published_in', PUBLISHED_IN))


STOPWORDS = {'gran', 'premio', 'grand', 'prix', 'trofeo', 'trofeu', 'trophee', 'coppa', 'memorial', 'circuito',
             'giro', 'vuelta', 'volta', 'tour', 'ronde', 'della', 'delle', 'dell', 'del', 'de', 'la', 'di', 'van',
             'ciclista', 'ciclismo', 'citta', 'ciudad', 'ayuntamiento', 'challenge', 'classic', 'clasica', 'race',
             # Championship words name a kind of race, not which one (Campionat de Menorca vs de Sabadell).
             'campionat', 'campeonato', 'campionato', 'championnat', 'championship', 'championships',
             'meisterschaft', 'kampioenschap', 'mistrzostwa', 'txapelketa', 'txapelketak', 'femeni', 'femenino',
             'femenina', 'carrera', 'cursa', 'prueba', 'social',
             # "Großer Preis der Sparkasse …" and "Großer Preis der Stadtwerke …" (normalization drops ß).
             'grosser', 'groer', 'preis', 'radrennen', 'kriterium'}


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


PT_CUP = re.compile(r'(\d{1,2})\s*(?:taca (?:de )?portugal|tp)\b')
PT_FIELDS = (('sub17', r'sub ?-?17'), ('esperancas', r'esperancas'), ('elite', r'elites?|sub ?-?23'), ('masters', r'masters?'),
             ('paraciclismo', r'paraciclismo'), ('feminina', r'feminin[ao]s?'))
PT_DROP = {'sub', '19', 'esperancas', 'feminina', 'femininas', 'feminino', 'femininos', 'masculina', 'masculinos',
           'de', 'do', 'da', 'dos', 'das', 'a', 'o', 'e'}


def portuguese_key(name):
    """"1ª Taça de Portugal Sub19 / CRI - Troféu José Poeira" and "Troféu José Poeira - 1ª TP Sub19"
    are the same cup round: here the number is the round, not an edition. Other races:
    "36º Grande Prémio do Minho" is "GP Minho - Sub19".
    """
    name = re.sub(r'\s*-?\s*\banulad[ao]\b.*$', '', name or '', flags=re.I)
    text = normalized(re.sub(r'(?<=\d)\s*\.?\s*[ªº°]\s*', ' ', name))
    cup = PT_CUP.search(text)
    if cup:
        fields = [field for field, words in PT_FIELDS if re.search(rf'\b(?:{words})\b', text)]
        return ' '.join(['taca de portugal', cup.group(1), *fields])
    key = re.sub(r'\b(?:grande premio|premio)\b', 'gp', calendar_key(name))
    return ' '.join(t for t in key.split() if t not in PT_DROP) or key


IRISH_ALIASES = (
    (re.compile(r'^.*\bemss (?:rd|round) (\d+)$'), r'emss round \1'),  # Ernie Magwood Super Six
    (re.compile(r'^(?:cycling ireland )?tt national championship$'), 'national tt championship'),
    (re.compile(r'^road race national championship$|^national tt and road race championship$'), 'national road race championship'),
    (re.compile(r'^(?:cycling ireland )?hill climb national championship$'), 'national hill climb championship'),
)
IRISH_DROP = {'memorial', 'race', 'races', 'road', 'rr', 'shield', 'cup', 'classic', 'town', 'centre', 'provincial', 'the', 'and'}


def irish_key(name):
    """Irish calendars write one race differently each year: "Mountnugent GP" / "Mountnugent Grand Prix",
    "Seamus Kennedy Memorial" / "Seamus Kennedy Memorial Road Race"."""
    key = calendar_key((name or '').split(' — ')[0])
    for words, short in (('grand prix', 'gp'), ('time trial', 'tt'), ('champ(?:s|ionships)', 'championship')):
        key = re.sub(rf'\b{words}\b', short, key)
    for pattern, alias in IRISH_ALIASES:
        if pattern.search(key):
            return pattern.sub(alias, key)
    return ' '.join(t for t in key.split() if t not in IRISH_DROP) or key


def romanian_key(name):
    """"CR Șosea Seniori #2 / Turul Ciclist al Clujului …, ediția a X-a" is "CR Sosea #4 | Turul Ciclist al Clujului …"."""
    text = re.sub(r'^\s*c[rn] (?:sosea|criterium)?\s*(?:seniori)?\s*#\s*\d+\s*[|/]\s*', '', normalized(name or ''))
    key = calendar_key(re.sub(r',?\s*\beditia\b.*$', '', text))
    return ' '.join(re.sub(r'(?:ului|ul)$', '', t) if len(t) > 4 else t for t in key.split())


def slovenian_key(name):
    """"VN IDRIJE 8.-10.5.2026" and "25. VN ŠENČURJA … - DP KRITERIJ 2026 - OCK" without dates and league labels."""
    return calendar_key(re.sub(r'\s-\s(?:OCK|DP|OMR)\b.*$', '', PrijavimSe.RANGE.sub(' ', name or '')))


GREEK_CHAMPIONSHIP = re.compile(r'\bpanellinio protathlima dromoy\b(?! u19)')


def greek_key(name):
    """"49ος ΓΥΡΟΣ ΘΥΣΙΑΣ (ΑΝΑΠΤΥΞΙΑΚΟΣ)" is "48ος ΓΥΡΟΣ ΘΥΣΙΑΣ (ΠΑΤΡΑ-ΚΑΛΑΒΡΥΤΑ) ΑΝΑΠΤΥΞΙΑΚΟΣ"; the national
    championship has a longer name in the calendar's later versions."""
    text = re.sub(r'\([^)]*\)', ' ', normalized(name or ''))
    if GREEK_CHAMPIONSHIP.search(text):
        return 'panellinio protathlima dromoy' + (' elit' if re.search(r'\belit\b', text) else '')
    key = calendar_key(re.sub(r'(?<!\S)\d+(?:os|o|i)(?=\s)|\banaptyxiakos\b', ' ', text))
    return key or calendar_key(name)


def lithuanian_key(name):
    """"Lidl Grand Prix Kačerginė", "Šiaulių m. dviračių lenktynės" (m. = town) without sponsor and town mark."""
    key = calendar_key(name)
    return ' '.join(t for t in key.split() if t not in ('lidl', 'm')) or key


LUXEMBOURG_RACES = (  # the calendar and the clubs name the same race differently
    (re.compile(r'\bfaber\b'), 'gp faber'), (re.compile(r'\bkropemann\b'), 'gp kropemann'), (re.compile(r'\btewes\b'), 'festival tewes'),
    (re.compile(r'\bdippach\b|\bgarage thommes\b'), 'gp dippach'),
    (re.compile(r'\bchampionnats? nationaux\b.*\bclm\b'), 'championnat national clm'),
    (re.compile(r'\bchampionnats? nationaux (?:sur|luxembourg) .*\broute\b'), 'championnat national route'),
)


def luxembourg_key(name):
    text = normalized(name or '')
    return next((alias for pattern, alias in LUXEMBOURG_RACES if pattern.search(text)), calendar_key(name))


BRITISH_RACES = (  # the series calendar and the organisers' entries name the same race differently
    (re.compile(r'\bnational junior time trial championships?\b'), 'national junior tt championship'),
    (re.compile(r'\bnational junior road race championships?\b'), 'national junior road championship'),
    (re.compile(r'\bjunior cicle classic\b'), 'cams junior cicle'), (re.compile(r'\bjunior tour of mendip\b'), 'junior tour of mendip'),
    (re.compile(r'\bharrogate nova\b.*\broad race\b'), 'harrogate nova road race'),
    (re.compile(r'^london academy\b.*\broad race\b'), 'london academy road race'),
)


def british_key(name):
    """Northern Irish races come from Cycling Ireland, the others from The British Continental."""
    text = normalized(name or '')
    alias = next((alias for pattern, alias in BRITISH_RACES if pattern.search(text)), None)
    return alias or irish_key(re.sub(r'\bsponsored by\b.*$|\bhandicap\b', ' ', text))


# Normalization drops ø and æ: "løbet" is "lbet", "linjeløb" and "linieløb" are "linjelb" and "linielb".
DANISH_STAGE = re.compile(r'[\s-]*\b(?:etape \d+|\d+\. ?etape)\b.*$')
DANISH_DROP = re.compile(r'\s-\s*jfm\b.*$|\bpowered by\b.*$|\balle licensklasser\b|\bikke a\b')
DANISH_RACES = (
    (re.compile(r'\bsilkeborglbet\b'), 'silkeborglbet'), (re.compile(r'\bck djurs\b'), 'ck djurs'),
    (re.compile(r'^dm (?:elite )?(?:tt|enkeltstart)\b'), 'dm enkeltstart'), (re.compile(r'^dm (?:elite |i )?lin[ij]elb\b'), 'dm linjelb'),
)


def danish_key(name):
    """One event for all stages ("Tour de Himmelfart 2026 - Etape 2 Gadeløb"), without sponsors and championship labels."""
    text = DANISH_STAGE.sub('', normalized(name or ''))
    return next((alias for pattern, alias in DANISH_RACES if pattern.search(text)), None) or calendar_key(DANISH_DROP.sub(' ', text))


def hungarian_key(name):
    """"Időfutam Tarján" is "XXXV. Tarjáni Időfutam": the town is an adjective in one of them. Sponsors change."""
    tokens = [t for t in calendar_key(name).split() if t not in ('mapei', 'premiumbike', 'tippmix')]
    return ' '.join(sorted(re.sub(r'(?<=\w{5})i$', '', t) for t in tokens)) or calendar_key(name)


GERMAN_RACES = (  # titles that change more than the edition number from one season to the next
    (re.compile(r'^(?:nrw meisterschaft strasse|lv meisterschaft strasse nrw)$'), 'lv meisterschaft strasse nrw'),
    # The national championship as the regional and as the UCI calendar name it.
    (re.compile(r'^deutsche meisterschaft strasse(?:nrennen)?\b|^national road championships germany$'), 'deutsche meisterschaft strasse'),
    (re.compile(r'\bwerner (?:poco )?fruhjahrs cup\b'), 'werner fruhjahrs cup'),
    (re.compile(r'\bolfener (?:poco )?fruhjahrs cup\b'), 'olfener fruhjahrs cup'),
    (re.compile(r'\bschmitter nacht\b'), 'schmitter nacht'), (re.compile(r'\bvolksbank giro glandorf\b'), 'volksbank giro glandorf'),
    (re.compile(r'\bgrosser diamant preis\b'), 'grosser diamant preis'), (re.compile(r'\bkleiner preis von buchholz\b'), 'kleiner preis von buchholz'),
    (re.compile(r'\brund um den sachsenring\b'), 'rund um den sachsenring'), (re.compile(r'\bczorneboh\b'), 'bergfahren am czorneboh'),
)


def german_key(name):
    """The regional calendars and last season's announcements name the same race differently."""
    text = ' '.join(re.findall(r'[a-z0-9]+', german(name)))
    return next((alias for pattern, alias in GERMAN_RACES if pattern.search(text)), None) or calendar_key(name)


# "Unibet esitleb Kalevi Meistrivõistlused kriteeriumis" is "Kalevi MV kriteeriumisõidus" a year later: the sponsor comes and goes.
ESTONIAN_TITLE = re.compile(r'\b(eesti|kalevi|tallinna|tartu) (?:mv|meistrivois\w+) (kriteerium|grupisoi|punktisoi|eraldistar)')
ESTONIAN_RACES = ((re.compile(r'\btartu noorte ?tuur\b'), 'tartu noorte tuur'), (re.compile(r'\belva tanavasoit\b'), 'elva tanavasoit'),
                  (re.compile(r'\botepaa (?:ratta)?ralli\b'), 'otepaa rattaralli'))


def estonian_key(name):
    """One key for a championship or tour whose sponsor or spelling changes.

    "Eesti Meistrivõistlused Kriteeriumis / 68. Elva Tänavasõit" is the street race of Elva, which held the championship.
    """
    text = normalized(re.sub(r'\([^()]*\)\s*$', '', name or ''))
    for pattern, key in ESTONIAN_RACES:
        if pattern.search(text):
            return key
    title = ESTONIAN_TITLE.search(text)
    return f'{title[1]} meistrivoistlused {title[2]}' if title else calendar_key(name)


NAME_KEYS = {
    # KNWU race names are "<event> — <race>"; the race part changes every year.
    'NL': lambda name: calendar_key((name or '').split(' — ')[0]),
    'PT': portuguese_key, 'IE': irish_key, 'GB': british_key, 'RO': romanian_key, 'SI': slovenian_key,
    # "Купа Каблешково | ДК", "48. Trofej Učka Open – NP cestovni uspon": the series or title follows the name.
    'BG': lambda name: calendar_key((name or '').split(' | ')[0]),
    'HR': lambda name: calendar_key((name or '').split(' – ')[0]),
    'GR': greek_key, 'LT': lithuanian_key, 'LU': luxembourg_key, 'DK': danish_key, 'HU': hungarian_key, 'DE': german_key, 'EE': estonian_key,
}


def race_key(country, name):
    """The part of a race name that stays the same from year to year in this country's calendars."""
    return NAME_KEYS.get(country, calendar_key)(name)


def distinctive(key):
    return {t for t in key.split() if len(t) >= 4 and t not in STOPWORDS}


def _days(a, b):
    return (dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days


def _anniversary(date):
    """Same weekday in the season being read (races keep their weekend)."""
    return (dt.date.fromisoformat(date) + dt.timedelta(days=364 * (YEAR - int(date[:4])))).isoformat()


def previous_editions(found, date, window):
    """Known races of the latest earlier season whose anniversary is close: a race may skip a season."""
    for year in reversed(PAST_YEARS):
        close = [r for r in found if r['date'].startswith(f'{year}-') and abs(_days(_anniversary(r['date']), date)) <= window]
        if close:
            return close
    return []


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

    def covers(self, url):
        # The road search, and events of other disciplines (site=ciclocross_it), which are never road races.
        p = urlsplit(url)
        site = parse_qs(p.query).get('site', ['strada_it'])[0]
        return (p.hostname == self.host and p.path.startswith('/ricerca-gare')
                and (site != 'strada_it' or p.path.rstrip('/') == '/ricerca-gare'))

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


class TranscribedPDF:
    """A season calendar published only as a PDF, read from a hand transcription.

    The transcription (data/<transcription_file>) is used only while the calendar
    page still links the exact PDF that was transcribed; a newer version goes to
    review. A row may name the earlier race it continues (`knownAs`) when the PDF
    writes the event's name differently.
    """
    transcription_file = None

    def transcription(self):
        path = Path(__file__).resolve().parent / 'data' / self.transcription_file
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None

    def transcribed_entries(self, data):
        entries = []
        for i, row in enumerate(data.get('entries', ()), 1):
            date, end, name = str(row.get('date', '')), str(row.get('enddate') or row.get('date', '')), _text(str(row.get('name', '')))
            sexes = row.get('sex')
            sexes = set(sexes) if isinstance(sexes, list) else {sexes}
            if (not re.fullmatch(rf'{YEAR}-\d{{2}}-\d{{2}}', date) or not re.fullmatch(rf'{YEAR}-\d{{2}}-\d{{2}}', end)
                    or end < date or not name or not sexes or not sexes <= {'U19M', 'U19W'}):
                raise ValueError(f'{self.name} calendar transcription row {i} is invalid')
            entry = _entry(eventId=f'pdf{YEAR}-{i:03d}', name=name, date=date, enddate=end, discipline=self.discipline,
                           category=str(row.get('category', '')), sexes=sexes, uci=False, road=True,
                           place=_text(str(row.get('place', ''))), region='',
                           sourceUrl=data['pdfUrl'], calendarUrl=self.PAGE)
            if row.get('knownAs'):
                entry['knownAs'] = _text(str(row['knownAs']))
            entries.append(entry)
        return entries


class BelgianCycling(TranscribedPDF):
    """Belgian Cycling: the national calendar (both regions, UCI and interclub races).

    Read from the JSON feed its own calendar page loads: a Google sheet with one
    tab per year. When the known sheet has no rows for the season, the page is
    asked which sheet it uses now. Stage races are listed once per day.

    The feed fills in only once the season's sheet goes live; before that the
    federation publishes the season as a PDF on the calendar page. An empty feed
    therefore means "not yet published", and a season PDF goes to manual review
    (its multi-column layout is not read automatically).
    """
    name, country, adapter = 'Belgian Cycling', 'BE', 'national-calendar-belgian-cycling-v1'
    host = 'www.belgiancycling.be'
    SHEET = '1tb5eU28qhBTp293r6iSaeDZX2TeWSXfp50mqRQiHRP4'
    PAGE = f'https://{host}/disciplines/weg/kalender/'
    same_day_same_race = True
    discipline, transcription_file = 'WEG', f'belgian-calendar-{YEAR}.json'
    PDF_LINK = re.compile(r'href=["\']([^"\'<>\s]+\.pdf)["\']', re.I)
    PAGE_SHEET = re.compile(r'<div class="calendar"[^>]*\bdata-discipline="weg"[^>]*\bdata-id="([\w-]{20,80})"')

    def __init__(self):
        self.feed_empty, self.season_pdf = False, None

    def feed(self, sheet):
        return f'https://{self.host}/wp-json/belgiancycling/v1/results?' + urlencode(
            {'ids': sheet, 'competition_ids': 'all', 'lang': 'nl', 'order': 'ASC',
             'start': f'{YEAR}-01-01', 'end': f'{YEAR}-12-31'})

    def seeds(self):
        return [self.feed(self.SHEET)]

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

    def parse(self, body, url):
        if self.covers(url):
            self.season_pdf = self.season_document(body, url)
            sheet = self.PAGE_SHEET.search(body)
            if sheet and sheet.group(1) != self.SHEET:
                return [], [self.feed(sheet.group(1))]
            return self.from_document(), []
        known_sheet = url == self.feed(self.SHEET)
        self.feed_empty = False
        if known_sheet:
            self.season_pdf = None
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
        # No row for this season: the page names the current sheet and the season PDF.
        self.feed_empty = True
        return ([], [self.PAGE]) if known_sheet else (self.from_document(), [])

    def from_document(self):
        """The feed is still empty, but this exact season PDF was transcribed by hand."""
        data = self.transcription() if self.season_pdf else None
        return self.transcribed_entries(data) if data and data.get('pdfUrl') == self.season_pdf else []

    @staticmethod
    def new_race_class(entry, sex):
        # Interclub/national junior classes (1.14, 2.14, 1.16 junior) or UCI MJ/WJ.
        return bool(re.search(r'\b[12]\.14\b|\b1\.16\b.*\bJUNIORS?\b|\bJUNIORS?\b.*\b1\.16\b|^[MW]J\b', entry['category'], re.I))

    def needs_detail(self, entry):
        return False


class EJL(PagedClasses):
    """Eesti Jalgratturite Liit: the season list shows no age categories and only the first day.

    The junior classes ("MJ" men, "NJ" women, "M/NJ" both) are in the name, on
    the event's page or in the race guide that page links ("JUHEND", a PDF). Most
    guides appear a few weeks before the race; until then an event only
    continues a race confirmed as U19.
    """
    name, country, adapter = 'EJL', 'EE', 'national-calendar-ejl-v1'
    host = 'ejl.ee'
    no_categories = True
    ITEM = re.compile(r'href="(https://ejl\.ee/voistlus/(\d{1,8}))">.*?<small>(\d{2})\.(\d{2})\.(\d{4})</small>.*?'
                      r'js-listjs-discipline">([^<]*)<.*?js-listjs-name">([^<]*)<.*?js-listjs-category">([^<]*)<', re.S)
    HEADER = re.compile(r'<small class="ms-1">\s*(\d{2})\.(\d{2})(?:-(\d{2})\.(\d{2}))?\.(\d{4})\s*</small></p>\s*<h1[^>]*>(.*?)</h1>(.*?)<footer', re.S)
    PLACE = re.compile(r'<h4[^>]*>(.*?)</h4>', re.S)
    GUIDE = re.compile(r'<a href="(https://portaal\.ejl\.ee/files/[0-9a-f-]{36}\.pdf)"[^>]*>([^<]*juhend[^<]*)</a>', re.I)
    JUNIOR = re.compile(r'\b(M/N|N/M|M|N)J\b')
    # "(M/NJ, M/NU, M/NE, M/N19-80+)" at the end of a name lists every class of the event.
    NAMED = re.compile(r'\(((?:[MN](?:/[MN])?(?:[JUE]\b|\d\d)[^,()]*,? ?)+)\)\s*$')
    # "VIII Otepää Rattaralli - võistlus jääb ära": cancelled.
    CANCELLED = re.compile(r'\s*[-–(]*\s*(?:\bvõistlus\s+)?\bjääb\s+ära\b.*$', re.I)

    def seeds(self):
        return ['https://ejl.ee/voistlused/voistluskalender/']

    def covers(self, url):
        return url.rstrip('/') == 'https://ejl.ee/voistlused/voistluskalender'

    def event_page(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and bool(re.fullmatch(r'/voistlus/\d{1,8}/?', p.path))

    def junior_sexes(self, text):
        found = {letter for label in self.JUNIOR.findall(text) for letter in label.split('/')}
        return {sex for letter, sex in (('M', 'U19M'), ('N', 'U19W')) if letter in found}

    def parse(self, body, url):
        entries = []
        for href, rid, day, month, year, discipline, name, category in self.ITEM.findall(body):
            if int(year) != YEAR or discipline.strip() != 'MNT':
                continue
            try:
                date = dt.date(int(year), int(month), int(day)).isoformat()
            except ValueError:
                continue
            listed = html.unescape(name).strip()
            name = self.CANCELLED.sub('', listed)
            named = self.NAMED.search(name)
            sexes = self.junior_sexes(named[1]) if named else {'U19M', 'U19W'}
            entries.append(_entry(eventId=rid, name=name, date=date, discipline='MNT', category=html.unescape(category).strip(),
                                  sexes=sexes, confirmedOnly=set() if named else sexes, fields=dict.fromkeys(sexes, 'junior') if named else {},
                                  uci=normalized(category) == 'uci', road=True, cancelled=name != listed,
                                  place='', region='', sourceUrl=href, calendarUrl=url))
        return entries, []

    def needs_detail(self, entry):
        return not entry['cancelled']

    def parse_detail(self, body, entry, guide=''):
        """Days, place and junior classes of one event; None when the page is not this event's."""
        header = self.HEADER.search(body)
        if not header or _text(header[6]) != ' '.join(entry['name'].split()):
            return None
        day, month, last_day, last_month, year = header.groups()[:5]
        try:
            first = dt.date(int(year), int(month), int(day))
            last = dt.date(int(year), int(last_month or month), int(last_day or day))
        except ValueError:
            return None
        if first.isoformat() != entry['date'] or not 0 <= (last - first).days <= 20:
            return None
        named, place = self.NAMED.search(entry['name']), self.PLACE.search(header[7])
        if str(YEAR) not in guide:
            guide = ''  # last season's guide
        juniors = self.junior_sexes(named[1] if named else f'{_text(header[7])} {guide}')
        # Without a class list the page says nothing about the juniors.
        fields = dict.fromkeys(juniors, 'junior') if juniors or named else dict.fromkeys(('U19M', 'U19W'), 'known')
        return {'sexes': set(fields), 'classes': sorted({'U19M': 'MJ', 'U19W': 'NJ'}[sex] for sex in juniors), 'fields': fields,
                'place': _text(place[1])[:80] if place else '', 'days': (last - first).days + 1, 'cancelled': False, 'enddate': last.isoformat()}

    def guide_link(self, body, detail):
        """The race guide to read, when the page itself names no junior class."""
        link = None if detail['classes'] else self.GUIDE.search(body)
        return link and link[1]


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
    # With index.php the address works whether or not the site rewrites its URLs; /kalender alone was gone on 26 December 2026.
    PAGE = f'https://{host}/index.php/kalender?view=events'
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
        return [f'{self.PAGE}&page=1']

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname in (self.host, 'www.' + self.host) and p.path.rstrip('/') in ('/kalender', '/index.php/kalender')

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
                                  calendarUrl=self.PAGE))
        page = int(parse_qs(urlsplit(url).query).get('page', ['1'])[0])
        more = [f'{self.PAGE}&page={page + 1}'] if len(items) >= 20 else []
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


class SharedPages:
    """Readers of one calendar for several countries: each page is fetched once per run."""
    _shared = {}

    def fetch_page(self, fetcher, url):
        if self._shared.get('fetcher') is not fetcher:
            self._shared.clear()
            self._shared['fetcher'] = fetcher
        if url not in self._shared:
            self._shared[url] = fetcher.get(url, {})
        return self._shared[url]


class FPC:
    """Federação Portuguesa de Ciclismo: the season calendar (fpciclismo.pt/calendario).

    The page shows the current month; a season comes from its own search form
    (one POST). A row gives the dates, name, place and class: 1.14/2.14 are
    junior men, 1.19/2.19 women (all categories), 1.13/2.13 "Esperanças" and
    CN national championships. Only the junior classes, or a women's race or
    championship that says Sub19, are new junior races; the women's cup and
    the Esperanças cup continue races already confirmed as U19.
    "a definir" means the place, not the date, is still open.
    """
    name, country, adapter = 'FPC', 'PT', 'national-calendar-fpc-v1'
    host, encoding = 'www.fpciclismo.pt', 'cp1252'
    PAGE = 'https://www.fpciclismo.pt/calendario'
    ROW = re.compile(r'<tr[^>]*>\s*<th scope="row"[^>]*>\s*(\d{2}-\d{2}-\d{4})\s*</th>\s*<th scope="row"[^>]*>\s*(\d{2}-\d{2}-\d{4})\s*</th>'
                     r'\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>', re.S)
    LINK = re.compile(r"pagina_ver\('(https://www\.fpciclismo\.pt/pagina/[\w%-]+)'\)")
    CANCELLED = re.compile(r'\s*[-–(]*\s*\b(?:anulad[ao]s?|cancelad[ao]s?|cancell?ed)\b.*$', re.I)
    NOT_ROAD = re.compile(r'\b(?:paraciclismo|gravel|pista|btt|xc[oce]|xcm|downhill|enduro|bmx|ciclocrosse|esports)\b')
    SUB19 = re.compile(r'\b(?:sub ?-?19|juniores|junior)\b')

    def seeds(self):
        return [self.PAGE]

    def covers(self, url):
        p = urlsplit(url)
        return (p.hostname, p.path.rstrip('/')) == (self.host, '/calendario')

    def fetch_page(self, fetcher, url):
        form = [('epoca_site', YEAR), ('epoca_site2', YEAR), ('mes_de_new', '01'), ('mes_ate_new', '12'),
                ('id_ambito_new', ''), ('id_ambito2_new', ''), ('classeprova_prova_new', '')]
        return fetcher.get(self.PAGE, {}, data=urlencode(form).encode())

    def parse(self, body, url):
        if 'name="epoca_site"' not in body:
            raise ValueError('FPC calendar page has no season form; layout may have changed')
        entries = []
        rows = list(self.ROW.finditer(body))
        for m, following in zip(rows, rows[1:] + [None]):
            try:
                start, end = (dt.datetime.strptime(d, '%d-%m-%Y').date() for d in m.group(1, 2))
            except ValueError:
                continue
            listed, place, category = _text(m.group(3)), _text(m.group(4)), _text(m.group(5))
            name = self.CANCELLED.sub('', listed)
            if start.year != YEAR or end < start or (end - start).days > 20 or not 2 <= len(name) <= 200:
                continue
            text = normalized(name)
            kind = re.match(r'[12]\.(1\d)\b', category)
            sexes, confirmed_only = set(), set()
            if kind and kind.group(1) == '14':
                sexes = {'U19M'}
            elif kind and kind.group(1) == '13':
                sexes = confirmed_only = {'U19M'}
            elif kind and kind.group(1) == '19':
                sexes = {'U19W'}
                confirmed_only = set() if self.SUB19.search(text) else {'U19W'}
            elif category == 'CN' and self.SUB19.search(text):
                sexes = {'U19M', 'U19W'}
            link = self.LINK.search(body, m.end(), following.start() if following else min(len(body), m.end() + 1500))
            key = race_key(self.country, name)
            entry = _entry(eventId=hashlib.sha256(f'{key}|{category}'.encode()).hexdigest()[:12], name=name,
                           date=start.isoformat(), enddate=end.isoformat(),
                           discipline='Estrada' if kind or category == 'CN' else category,
                           category=category, sexes=set(sexes), confirmedOnly=set(confirmed_only), uci=False,
                           road=bool(kind or category == 'CN') and not self.NOT_ROAD.search(text), cancelled=name != listed,
                           place='' if normalized(place) in ('a definir', 'tbc', 'tba') else place, currentPlace=True, region='',
                           sourceUrl=link.group(1) if link else self.PAGE, calendarUrl=self.PAGE)
            if key.startswith('taca de portugal '):
                # A numbered cup round is the same round wherever it falls in the season.
                entry['windowDays'] = 150
            entries.append(entry)
        return entries, []

    def needs_detail(self, entry):
        return False

    @staticmethod
    def new_race_class(entry, sex):
        return sex not in entry['confirmedOnly']

    @staticmethod
    def open_race(entry, sex):
        return False  # the calendar does not say with whom the juniors race


class CyclingIreland(SharedPages):
    """Cycling Ireland: the event feed behind cyclingireland.ie/events/find-an-event.

    One feed covers the island: events in the six Northern Irish counties are
    listed under the United Kingdom, the others under Ireland, as in the 2026
    records. The feed carries no age categories, so an event only continues a
    race already confirmed as U19. A stage race is listed once per stage.
    "DRAFT" there means that entries are not open yet (the federation's own
    calendar shows those events too); "ARCHIVED" events are not shown.
    """
    host, id_prefix = 'eventmaster.ie', 'CI'
    PAGE = 'https://www.cyclingireland.ie/events/find-an-event/'
    TOKEN = '6c8e7d8c-e21e-11f0-b991-021e85266b6b'  # public: the calendar page's own widget sends it
    NORTH = {'antrim', 'armagh', 'derry', 'londonderry', 'down', 'fermanagh', 'tyrone'}
    ROAD = {'Road Race', 'Time Trial', 'Criterium', 'Hill Climb'}
    known_confirmed_only, no_categories = True, True
    # "… - Stage 2", "… - SENIORS STAGE 4", "… - Cotter Cup Day 1", "… 3-day - SENIORS T T", "Newry 3 day - 1".
    STAGE = re.compile(r'\s+-\s+(?:(?:[^-]*\b)?(?:stage|stgae|day)\s*\d[^-]*|(?:seniors?\s+)?(?:t ?t|s\d|\d))\s*$', re.I)
    OTHER_FIELD = re.compile(r'\b(?:youth|masters|paracycling|beginner)\b')
    _shared = {}

    def __init__(self, name, country):
        self.name, self.country = name, country
        self.adapter = f'national-calendar-cycling-ireland-{country.lower()}-v1'

    def seeds(self):
        return [f'https://{self.host}/api/eventcycling/get-events?' + urlencode(
            {'token': self.TOKEN, 'dateFrom': f'{YEAR}-01-01', 'dateTo': f'{YEAR}-12-31', 'eventType': 'Competitive',
             'eventCategory': 'Road', 'currentPage': 1, 'pastEvents': 'true'})]

    def covers(self, url):
        p = urlsplit(url)
        return (p.hostname, p.path.rstrip('/')) in ((self.host, '/api/eventcycling/get-events'),
                                                    ('www.cyclingireland.ie', '/events/find-an-event'))

    def parse(self, body, url):
        rows = json.loads(body)['data']  # one answer holds the whole season, whatever the page number
        if not isinstance(rows, list):
            raise ValueError('Cycling Ireland event feed is not a list')
        entries = []
        for row in rows:
            county = ' '.join(str(row.get('county') or '').split())
            north = normalized(county).removeprefix('co. ').removeprefix('co ') in self.NORTH
            if row.get('status') not in ('DRAFT', 'PUBLISHED') or north != (self.country == 'GB'):
                continue
            try:
                date = dt.datetime.strptime(str(row.get('eventDate')), '%d/%m/%Y').date()
            except ValueError:
                continue
            listed, rid = ' '.join(html.unescape(str(row.get('eventName') or '')).split()), str(row.get('eventId') or '')
            if date.year != YEAR or not 2 <= len(listed) <= 200 or not re.fullmatch(r'[A-Za-z0-9_-]{4,40}', rid):
                continue
            kind = str(row.get('eventSubCategory') or '')
            text = normalized(listed)
            entries.append(_entry(eventId=rid, name=self.STAGE.sub('', listed), date=date.isoformat(), discipline=kind,
                                  category=kind, sexes={'U19M', 'U19W'}, uci=False,
                                  road=kind in self.ROAD and not self.OTHER_FIELD.search(text),
                                  cancelled=bool(re.search(r'\bcancell?ed\b', text)), place=county, currentPlace=True, region='',
                                  sourceUrl=self.PAGE, calendarUrl=self.PAGE))
        return entries, []

    def finalize(self, entries):
        """Stages of one event on consecutive days are one race; the rounds of a league stay separate.

        All days of an event share its ID, so a further race of the same event gets its date added.
        """
        groups = defaultdict(list)
        for entry in entries:
            groups[(entry['eventId'], normalized(entry['name']), entry['road'], entry['cancelled'])].append(entry)
        result, used = [], set()
        for (eid, *_), days in sorted(groups.items(), key=lambda item: min(e['date'] for e in item[1])):
            runs = []
            for day in sorted(days, key=lambda e: e['date']):
                if runs and _days(day['date'], runs[-1]['enddate']) in (0, 1):
                    runs[-1]['enddate'] = day['date']
                else:
                    runs.append(dict(day))
            for run in runs:
                if eid in used:
                    run['eventId'] = f"{eid}-{run['date'][5:].replace('-', '')}"
                used.add(eid)
                result.append(run)
        return result

    def needs_detail(self, entry):
        return False

    @staticmethod
    def new_race_class(entry, sex):
        return False


class BadenWuerttemberg(TranscribedPDF):
    """The joint road calendar of the Baden and Württemberg cycling federations (a PDF).

    The national German calendar (rad-net.de) does not allow automated reading;
    this is the regional federations' own calendar. It has no age categories
    except for junior league and championship rows, so the other rows only
    continue races already confirmed as U19.
    """
    name, country, adapter = 'Baden-Württemberg', 'DE', 'national-calendar-bawue-v1'
    host, id_prefix, discipline = 'wrsv.de', 'BAWUE', 'Straße'
    PAGE = 'https://wrsv.de/sportarten/strasse/bahn/cyclocross/termine'
    transcription_file = f'bawue-calendar-{YEAR}.json'
    known_confirmed_only, no_categories = True, True
    PDF_LINK = re.compile(r'href=["\']([^"\'<>]+\.pdf)["\']', re.I)

    def __init__(self):
        self.season_pdf = None

    def seeds(self):
        return [self.PAGE]

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and p.path.rstrip('/') == urlsplit(self.PAGE).path

    def parse(self, body, url):
        self.season_pdf = None
        for href in self.PDF_LINK.findall(body):
            link = urljoin(url, html.unescape(href).strip())
            p = urlsplit(link)
            if p.scheme == 'https' and p.hostname == self.host and re.search(rf'renntermine_{YEAR}_bawue', p.path, re.I):
                self.season_pdf = link
                break
        data = self.transcription()
        if self.season_pdf and data and data.get('pdfUrl') == self.season_pdf:
            return self.transcribed_entries(data), []
        return [], []

    def empty_season(self):
        if not self.season_pdf:
            return None
        return {'unpublished': True, 'review': [{
            'sourceUrl': self.season_pdf, 'category': 'pdf_2027_review',
            'reason': f'{self.name} published a new version of its {YEAR} road calendar PDF; compare it with '
                      f'data/{self.transcription_file} by hand and update the transcription.'}]}

    def needs_detail(self, entry):
        return False

    @staticmethod
    def new_race_class(entry, sex):
        # "BL Junioren" (junior national league), "DM EZF U19": rows that name the junior category.
        return bool(re.search(r'\bu19\b|\bjunioren\b', normalized(entry['category'])))


class TribeEvents:
    """A federation calendar on the WordPress plugin The Events Calendar (its public events API).

    The road calendar has series ("CR Șosea", "Шосе"), not age categories, so
    an event only continues a race already confirmed as U19.
    """
    known_confirmed_only, no_categories = True, True
    PER_PAGE = 50

    def __init__(self, name, country, host, categories, title=None):
        self.name, self.country, self.host = name, country, host
        self.categories = {normalized(c) for c in categories}
        self.title = title  # events of other categories are road events when the title says so
        self.adapter = f"national-calendar-{name.lower().replace(' ', '-')}-v1"

    def page_url(self, page):
        return f'https://{self.host}/wp-json/tribe/events/v1/events?' + urlencode(
            {'start_date': f'{YEAR}-01-01', 'end_date': f'{YEAR}-12-31', 'per_page': self.PER_PAGE, 'page': page})

    def seeds(self):
        return [self.page_url(1)]

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and p.path.startswith('/wp-json/tribe/events/')

    def parse(self, body, url):
        data = json.loads(body)
        if not isinstance(data.get('events'), list):
            raise ValueError(f'{self.name} calendar answer has no event list')
        entries = []
        for event in data['events']:
            try:
                eid = int(event['id'])
                start, end = (dt.date.fromisoformat(str(event[k])[:10]) for k in ('start_date', 'end_date'))
                link = canonical(event['url'])
            except (KeyError, TypeError, ValueError):
                continue
            name = _text(str(event.get('title') or ''))
            if (start.year != YEAR or end < start or (end - start).days > 20 or urlsplit(link).hostname != self.host
                    or not 2 <= len(name) <= 200):
                continue
            categories = [html.unescape(str(c.get('name') or '')) for c in event.get('categories') or [] if isinstance(c, dict)]
            series, text = {normalized(c) for c in categories}, normalized(name)
            venue = event.get('venue') if isinstance(event.get('venue'), dict) else {}
            entries.append(_entry(eventId=str(eid), name=name, date=start.isoformat(), enddate=end.isoformat(),
                                  discipline=', '.join(categories), category=', '.join(categories), sexes={'U19M', 'U19W'},
                                  uci=bool(re.search(r'\buci\b', text)),
                                  road=bool(self.categories & series) or bool(self.title and self.title.search(text)),
                                  cancelled=bool(re.search(r'\b(?:cancell?ed|anulat\w*|otmenen\w*)\b', text)),
                                  place=_text(str(venue.get('city') or '')), region='', sourceUrl=link,
                                  calendarUrl=f'https://{self.host}/'))
        page = int(parse_qs(urlsplit(url).query).get('page', ['1'])[0])
        pages = int(data.get('total_pages') or 1)
        return entries, [self.page_url(n) for n in range(2, min(pages, 10) + 1)] if page == 1 else []

    def empty_season(self):
        return {'unpublished': True, 'review': []}  # the federation has not entered this season's events yet

    def needs_detail(self, entry):
        return False

    @staticmethod
    def new_race_class(entry, sex):
        return False


class LowerSaxony(TribeEvents):
    """Radsportverband Niedersachsen: licensed road, cross and gravel races are one category of its events.

    "vorbehaltlich Zustimmung FK Rennsport/MTB" in the description: the date is not approved yet.
    """
    published_in = REGIONAL_CALENDAR
    NOT_ROAD = re.compile(r'\bcross\w*|\bcyclo ?cross|cross\b|\bquerfeldein\w*|\bgravel\b|\bmtb\b|\bbahn\b')

    def parse(self, body, url):
        entries, more = super().parse(body, url)
        notes = {str(e.get('id')): german(_text(str(e.get('description') or ''))) for e in json.loads(body)['events'] if isinstance(e, dict)}
        for entry in entries:
            entry.update(pending=bool(PROVISIONAL.search(notes.get(entry['eventId'], ''))),
                         cancelled=bool(CANCELLED.search(german(entry['name']))),
                         road=entry['road'] and not self.NOT_ROAD.search(german(entry['name'])))
        return entries, more


class PrijavimSe(SharedPages):
    """prijavim.se: the race calendar in which the Slovenian Cycling Federation (KZS) publishes its races.

    A month page gives each event's sport, first two leagues, place and
    country; the event page lists all leagues. It is read for federation road
    events, cached and refreshed weekly. "OCK - mladinci" is the federation's
    junior league, "HBS - cestovni" the Croatian road calendar. Croatian
    races are on the same pages, so the two readers share them.
    """
    host = 'prijavim.se'
    MONTHS = {m: i for i, m in enumerate(('JAN', 'FEB', 'MAR', 'APR', 'MAJ', 'JUN', 'JUL', 'AVG', 'SEP', 'OKT', 'NOV', 'DEC'), 1)}
    SEASON = range(3, 11)
    classes_from_detail = True
    LEAGUE = re.compile(r'>\s*((?:OCK|HBS)\s*-\s*[^<]{2,40}?)\s*<')
    # A card shows a stage race on one day; the name then gives all of them ("17.6. - 20.6.2027", "8.-10.5.2027").
    RANGE = re.compile(r'(\d{1,2})\.\s*(?:(\d{1,2})\.)?\s*-\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(?:(\d{4})|$)')
    _shared = {}

    def __init__(self, name, country, flag):
        self.name, self.country, self.flag = name, country, flag
        self.adapter = f'national-calendar-prijavimse-{country.lower()}-v1'

    def seeds(self):
        return [f'https://{self.host}/calendar/period/{YEAR}-{month:02d}' for month in self.SEASON]

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and (p.path.rstrip('/') in ('/calendar', '/calendar/ics_feed')
                                            or p.path.startswith('/calendar/period/'))

    def dates(self, day, name):
        """The event's days; None when the name gives a range that does not include the card's day."""
        m = self.RANGE.search(name)
        if not m:
            return day, day
        try:
            end = dt.date(int(m.group(5) or YEAR), int(m.group(4)), int(m.group(3)))
            start = dt.date(end.year, int(m.group(2) or end.month), int(m.group(1)))
        except ValueError:
            return None
        return (start, end) if start <= day <= end and (end - start).days <= 20 else None

    def parse(self, body, url):
        month = int(urlsplit(url).path.rsplit('-', 1)[1])
        if 'id="kc-view-list"' not in body:
            raise ValueError('prijavim.se month page has no event list; layout may have changed')
        entries = []
        for card in re.split(r'(?=<article id="event_\d+")', body)[1:]:
            card = card.split('</article>', 1)[0]
            eid = re.match(r'<article id="event_(\d{1,8})"', card)
            day = re.search(r'kc-card__day">\s*(\d{1,2})\s*<', card)
            mon = re.search(r'kc-card__mon">\s*([A-Z]{3})\s*<', card)
            title = eid and re.search(r'kc-card__title">\s*<a href="(https://prijavim\.se/calendar/checkings/' + eid.group(1) +
                                      r'/[^"]*)"[^>]*>(.*?)</a>', card, re.S)
            place = re.search(r'kc-place">(.*?)</span>\s*<img[^>]*alt="([^"]*)"', card, re.S)
            leagues = [' '.join(html.unescape(c).split()) for c in re.findall(r'kc-chip">([^<]*)<', card)]
            if not (day and mon and title and place) or self.MONTHS.get(mon.group(1)) != month or place.group(2) != self.flag:
                continue
            name = _text(title.group(2))
            try:
                dates = self.dates(dt.date(YEAR, month, int(day.group(1))), name)
            except ValueError:
                continue
            if not dates or not 2 <= len(name) <= 200:
                continue
            text = normalized(name)
            entries.append(_entry(eventId=eid.group(1), name=name, date=dates[0].isoformat(), enddate=dates[1].isoformat(),
                                  discipline='Cestno kolesarstvo', category='Cestno kolesarstvo',
                                  # Provisional: the event page's leagues replace them.
                                  sexes={'U19M', 'U19W'}, confirmedOnly={'U19W'}, uci=bool(re.search(r'\buci\b', text)),
                                  road='kc-tag">Cestno kolesarstvo<' in card and any(re.match(r'OCK|HBS', c) for c in leagues),
                                  cancelled=bool(re.search(r'\b(?:odpoved\w*|otkazan\w*)\b', text)), place=_text(place.group(1)),
                                  region='', sourceUrl=title.group(1), calendarUrl=url))
        return entries, []

    def needs_detail(self, entry):
        return entry['road']

    def parse_detail(self, body, entry):
        """All leagues of one event; None when the page is not this event."""
        if entry['name'] not in _text(body):
            return None
        leagues = sorted({' '.join(html.unescape(c).split()) for c in self.LEAGUE.findall(body)})
        text = normalized(' '.join(leagues))
        sexes = set()
        if re.search(r'\bmladinci\b|\bhbs - cestovni\b', text):
            # Junior women ride in the same league; only a confirmed women's race is continued.
            sexes = {'U19M', 'U19W'}
        elif re.search(r'\bzenske\b|\bmladinke\b', text):
            sexes = {'U19W'}
        return {'sexes': sexes, 'classes': leagues, 'cancelled': False, 'enddate': entry['enddate']}

    @staticmethod
    def new_race_class(entry, sex):
        return sex == 'U19M' and bool(re.search(r'\bmladinci\b', normalized(entry['category'])))

    @staticmethod
    def open_race(entry, sex):
        return False


class CFM:
    """Cycling Federation of Macedonia: its public race API, with every race's categories."""
    name, country, adapter = 'CFM', 'MK', 'national-calendar-cfm-v1'
    host = 'cfm.org.mk'
    ROAD, JUNIOR = 1, {5: 'U19M', 6: 'U19W'}

    def page_url(self, page):
        return f'https://{self.host}/api/races/?' + urlencode({'ordering': '-date', 'page': page})

    def seeds(self):
        return [self.page_url(1)]

    def covers(self, url):
        p = urlsplit(url)
        return p.hostname == self.host and p.path.rstrip('/') == '/api/races'

    def parse(self, body, url):
        entries, dates = [], []
        for race in json.loads(body)['results']:
            try:
                rid, date = int(race['id']), dt.date.fromisoformat(str(race['date']))
            except (KeyError, TypeError, ValueError):
                continue
            dates.append(date)
            name = _text(str(race.get('name') or ''))
            if date.year != YEAR or not 2 <= len(name) <= 200:
                continue
            entries.append(_entry(eventId=str(rid), name=name, date=date.isoformat(), discipline=str(race.get('discipline_name') or ''),
                                  category='', sexes={self.JUNIOR[c] for c in race.get('categories') or [] if c in self.JUNIOR},
                                  uci=bool(re.search(r'\buci\b', normalized(name))),
                                  road=race.get('discipline') == self.ROAD and not race.get('foreign_race'),
                                  place=_text(str(race.get('location') or '')), region='',
                                  sourceUrl=f'https://{self.host}/api/races/{rid}/', calendarUrl=self.page_url(1)))
        page = int(parse_qs(urlsplit(url).query).get('page', ['1'])[0])
        # Newest first: continue while the whole page is still in the season.
        return entries, [self.page_url(page + 1)] if dates and min(dates).year >= YEAR and page < 10 else []

    def needs_detail(self, entry):
        return False

    @staticmethod
    def new_race_class(entry, sex):
        return True  # the federation lists this junior category for the race


READERS = (FCI(), RFEC(), CyclingVlaanderen(), KNWU(), SwissCycling(), BelgianCycling(), EJL(), NCF(), PZKol(),
           CyclingAustria(), FPC(), CyclingIreland('Cycling Ireland', 'IE'), CyclingIreland('Cycling Ireland (Ulster)', 'GB'),
           BadenWuerttemberg(), *GERMAN_REGIONS,
           LowerSaxony('RSV NDS', 'DE', 'radsportverband-niedersachsen.de', ('Termine Radrennsport und CycloCross', 'Termine Radrennsport')),
           TribeEvents('FRC', 'RO', 'federatiadeciclism.ro', ('Sosea', 'CR Sosea'),
                       re.compile(r'\bnationale? de sosea\b|\bcriterium\b')),
           TribeEvents('BCU', 'BG', 'cycling.bg', ('Шосе', 'Критериум')),
           PrijavimSe('KZS', 'SI', 'SLOVENIJA'), PrijavimSe('HBS', 'HR', 'CROATIA'), CFM(),
           EOP(), CCF(), LDSF(), FSCL(), *EVENT_LISTS, *FEDERATION_LISTS,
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
        if hasattr(reader, 'transcription') and url == (reader.transcription() or {}).get('pdfUrl'):
            return reader.name  # the PDF version whose rows are already in data/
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
                if response['body'].startswith(b'%PDF-') and hasattr(reader, 'parse_words'):
                    found, more = reader.parse_words(parse_words(pdf_markup(response['body']))), []
                else:
                    body = response['body'].decode(getattr(reader, 'encoding', 'utf-8'), errors='replace')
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
            if entry['date'].startswith(f'{YEAR}-'):
                unique.setdefault(entry['eventId'], entry)
        if entries and not unique:
            unpublished = True  # the federation still answers with an earlier season (FCI)
        if not unique and not errors and hasattr(reader, 'empty_season'):
            notice = reader.empty_season()
            if notice:
                unpublished = unpublished or notice['unpublished']
                review.extend(notice['review'])
        results[reader.name] = {'reader': reader, 'entries': list(unique.values()), 'pages': pages, 'errors': errors,
                                'unpublished': unpublished and not unique}
        before = (previous.get(reader.name) or {}).get('entries', 0)
        if not unique and not errors and before >= 5:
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


def _guide_text(fetcher, link):
    """The text of a race guide (PDF); empty when it cannot be read, so the page alone counts until the next check."""
    try:
        return run_pdftotext(fetcher.get(link, {})['body'], '-layout', '-nopgbrk')
    except Exception:
        return ''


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
            body = response['body'].decode('utf-8', errors='replace')
            detail = reader.parse_detail(body, entry)
            if detail and hasattr(reader, 'guide_link') and (link := reader.guide_link(body, detail)):
                detail = reader.parse_detail(body, entry, _guide_text(fetcher, link)) or detail
        except Exception:
            continue
        if detail is not None:
            cache[str(entry['eventId'])] = {'sexes': sorted(detail['sexes']), 'classes': detail['classes'][:10],
                                            'checkedOn': today.isoformat()}
            for key in ('fields', 'place', 'days'):
                if detail.get(key):
                    cache[str(entry['eventId'])][key] = detail[key]
    for entry in entries:
        known = cache.get(str(entry['eventId']))
        entry['sexes'] = set(known['sexes']) if known else set()
        entry['fields'] = dict((known or {}).get('fields', {}))
        # The page does not say how the juniors race: only a U19-confirmed race can be continued.
        entry['confirmedOnly'] = ((set(entry.get('confirmedOnly', ())) - set(entry['fields']))
                                  | {sex for sex, field in entry['fields'].items() if field == 'known'})
        if known and known.get('days'):
            # The list gives the first day only.
            entry['enddate'] = (dt.date.fromisoformat(entry['date']) + dt.timedelta(days=known['days'] - 1)).isoformat()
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
    """Known races under the entry's name, the earlier name the reader gives (`knownAs`) or, for
    a series with one race per town, the name with the town."""
    names = (entry.get('knownAs'), entry['name'], entry.get('place') and series_name(entry))
    names = dict.fromkeys(race_key(reader.country, n) for n in names if n)
    found = {race['id']: race for name in names for race in index.get((reader.country, sex, name), [])}
    return list(found.values())


def plan(results, races, now, edition):
    """Turn calendar entries into evidence, new editions, review items and a report.

    `races` are current records (overlay applied, this season's included).
    `edition` is confirmations.edition, passed in to keep imports one-way.
    """
    index = index_races(races)
    by_source2026 = defaultdict(list)
    races_2027 = [r for r in races if r['date'].startswith(f'{YEAR}-') and not r.get('duplicate')]
    for race in races_2027:
        if race.get('source2026Id'):
            by_source2026[race['source2026Id']].append(race)
    out = {'verified': [], 'proposed': [], 'newEditions': [], 'review': [], 'unmatched': [], 'places': [], 'stats': {},
           'cancelled': [], 'listed': set()}
    added_now = set()  # editions added by an earlier reader in this run
    evidence_seen = set()  # a combined M/Ž race is matched once per junior category
    for name, result in results.items():
        reader = result['reader']
        stats = {'pages': result['pages'], 'pageErrors': len(result['errors']), 'entries': len(result['entries']),
                 'juniorRoadEntries': 0, 'matchedExisting2027': 0, 'newEditions': 0, 'leftToUciCalendar': 0,
                 'ambiguous': 0, 'outsideDateWindow': 0, 'unmatched': 0, 'cancelled': 0, 'missingEndDate': 0,
                 'notYetApproved': 0, 'newRaces': 0, 'withoutCategory': 0, 'notYetPublished': bool(result.get('unpublished'))}
        additions, unknown, combined_done = [], [], set()
        continued = {}  # earlier race and category -> date of the entry that continues it
        entries = merge_day_entries(reader.country, result['entries'])
        numbered = NumberedEntries(reader, entries)
        for entry in entries:
            if not entry['road'] or not entry['sexes']:
                continue
            stats['juniorRoadEntries'] += 1
            if entry.get('severalRaces'):
                # One row for races in several towns: a person adds them once each is known.
                stats['severalRaces'] = stats.get('severalRaces', 0) + 1
                out['unmatched'].extend({**entry_label(reader, entry, sex), 'reason': SEVERAL_RACES} for sex in sorted(entry['sexes']))
                continue
            if entry.get('cancelled'):
                stats['cancelled'] += 1
                for sex in sorted(entry['sexes']):
                    race = same_event_id(reader, entry, sex, races_2027)
                    if race:
                        out['cancelled'].append({'raceId': race['id'], 'sourceUrl': entry['sourceUrl'], 'adapter': reader.adapter})
                continue
            if entry.get('pending'):
                stats['notYetApproved'] += 1
                continue
            for sex in sorted(entry['sexes']):
                # A race the calendar lists under its own number on another date is not this one.
                found = [r for r in candidates(index, reader, entry, sex) if not numbered.lists_elsewhere(r, entry, sex)]
                window = entry.get('windowDays', WINDOW_DAYS)
                if getattr(reader, 'known_confirmed_only', False) or sex in entry.get('confirmedOnly', ()):
                    # No category on the calendar: only a U19-confirmed race can be continued.
                    found = [r for r in found if r.get('bucket', 'confirmed') == 'confirmed']
                in_window_27 = [r for r in found if r['date'].startswith(f'{YEAR}-')
                                and abs(_days(r['date'], entry['date'])) <= window]
                in_window_26 = [r for r in previous_editions(found, entry['date'], window)
                                if not any(numbered.lists_elsewhere(e, entry, sex) for e in by_source2026.get(r['id'], []))]
                linked = {r['id']: r for o in in_window_26 for r in by_source2026.get(o['id'], [])}
                existing = {r['id']: r for r in in_window_27} | linked
                same_id = same_event_id(reader, entry, sex, races_2027)
                if same_id:
                    # The calendar's own event number names the race, whatever it is called now
                    # ("Swiss Road Series - GP Filona", a regional championship title added).
                    existing = {same_id['id']: same_id}
                elif not existing and getattr(reader, 'same_day_same_race', False):
                    existing = {r['id']: r for r in races_2027 if r.get('countryCode') == reader.country and sex in race_sexes(r)
                                # A race this calendar lists under its own number is another one.
                                and r.get('officialEventId') not in numbered.by_number and same_race_and_day(entry, r)}
                label = entry_label(reader, entry, sex)
                if len(existing) > 1:
                    stats['ambiguous'] += 1
                    out['review'].append({'sourceUrl': entry['sourceUrl'], 'category': 'identity_conflict',
                                          'reason': f'{reader.name} calendar entry matches several {YEAR} races',
                                          'raceIds': sorted(existing)})
                    continue
                if existing:
                    target = next(iter(existing.values()))
                    stats['matchedExisting2027'] += 1
                    out['listed'].add(target['id'])
                    if entry.get('currentPlace') and entry['place'] and not target.get('place'):
                        out['places'].append({'raceId': target['id'], 'place': entry['place'], 'sourceUrl': entry['sourceUrl'],
                                              'adapter': reader.adapter})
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
                far = False
                if not in_window_26 and 'windowDays' not in entry and sex not in entry.get('confirmedOnly', ()):
                    in_window_26 = moved_edition(reader, entry, sex, found, by_source2026, numbered)
                    far = bool(in_window_26)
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
                    # Two earlier races under one name (a renumbered series stage): the
                    # anniversary within a week decides, when the other is clearly further.
                    gaps = sorted((abs(_days(_anniversary(r['date']), entry['date'])), r['id'], r) for r in in_window_26)
                    if gaps[0][0] <= 7 and gaps[1][0] - gaps[0][0] >= 7:
                        in_window_26 = [gaps[0][2]]
                if len(in_window_26) > 1:
                    stats['ambiguous'] += 1
                    out['review'].append({'sourceUrl': entry['sourceUrl'], 'category': 'identity_conflict',
                                          'reason': f'{reader.name} calendar entry matches several known races; no {YEAR} edition added',
                                          'raceIds': sorted(r['id'] for r in in_window_26), 'entry': review_entry(entry, sex)})
                    continue
                if entry['uci']:
                    stats['leftToUciCalendar'] += 1
                    continue
                if entry['enddate'] is None:
                    stats['missingEndDate'] += 1
                    continue
                original = in_window_26[0]
                if continued.setdefault((original['id'], sex), entry['date']) != entry['date']:
                    # One edition per season: an entry on another date is a race of its own.
                    unknown.append((entry, sex, label))
                    continue
                if original.get('sex') == COMBINED:
                    if original['id'] in combined_done:
                        continue  # the other junior category of the same combined edition
                    # The new edition covers the categories the calendar lists now.
                    unproven = set() if original.get('bucket', 'confirmed') == 'confirmed' else set(entry.get('confirmedOnly', ()))
                    both = {'U19M', 'U19W'} <= entry['sexes'] - unproven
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
                                          'reason': f'{reader.name} calendar entry may duplicate an existing {YEAR} race; no edition added',
                                          'raceIds': sorted(r['id'] for r in twins), 'entry': review_entry(entry, sex)})
                    continue
                new = edition(original, fields, entry['sourceUrl'], now)
                new.update(name=entry['name'],
                           officialEventId=f'{reader.country}-{id_prefix(reader)}-{entry["eventId"]}',
                           sourceLinks=sorted({entry['sourceUrl'], entry['calendarUrl']}),
                           status=status_text(reader, f'{YEAR} dates published {PUBLISHED_IN}.'))
                if championship_days(entry['name'], fields):
                    new.update(type='Road race', status=status_text(reader, CHAMPIONSHIP_STATUS))
                if (entry.get('currentPlace') or (far and entry.get('place'))) and moved(original.get('place'), entry['place']):
                    new.update(place=entry['place'], region=entry['region'], lat=None, lon=None, precision='')
                if not reader.new_race_class(entry, sex) and joins_adults(reader, entry, sex):
                    new.update(openRace=1, status=status_text(reader, OPEN_STATUS.replace('New open race', 'Open race')))
                additions.append({'newEdition': new, 'sourceUrl': entry['sourceUrl'], 'adapter': reader.adapter})
        editions = len(additions)
        additions += new_races(reader, unknown, races_2027, now, edition, stats, out, numbered,
                               [item['newEdition'] for item in additions])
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
    published = [r for r in races_2027 if r['id'] not in added_now]
    out['review'].extend(missing_races(results, published, out['listed'], now[:10], event_number))
    return out


SEVERAL_RACES = 'one calendar entry for races in several places; not added'


def entry_label(reader, entry, sex):
    return {'country': reader.country, 'federation': reader.name, 'eventId': entry['eventId'], 'name': entry['name'],
            'date': entry['date'], 'sex': sex, 'category': entry['category'], 'sourceUrl': entry['sourceUrl']}


def _overlaps(race, start, end):
    return race['date'] <= end and (race.get('enddate') or race['date']) >= start


def race_kind(name, fields, numbered=False):
    """Race type from the name and dates. A one-day entry is never a stage race,
    whatever its class code (Spanish regional codes starting with 2 are not stage races)."""
    if TIME_TRIAL_NAME.search(normalized(name)):
        return 'Time trial'
    if CHAMPIONSHIP_NAME.search(normalized(name)):
        return 'Road race'
    if numbered or fields['date'] != fields['enddate'] or STAGE_NAME.search(normalized(name)):
        return 'Stage race'
    return 'Road race'


def championship_days(name, fields):
    """A championship listed only with the days of the whole event: juniors race on one of them."""
    return fields['date'] != fields['enddate'] and bool(CHAMPIONSHIP_NAME.search(normalized(name)))


def moved(before, now):
    """The calendar's place is not last year's: another town or county, or not decided yet."""
    before, now = normalized(before or ''), normalized(now or '')
    return not now or not (now in before or (before and before in now))


# A town's first word that many towns share: the next word belongs to its name.
COMMON_TOWN_WORDS = {'mont', 'saint', 'sainte', 'sint', 'villers', 'grand', 'petit', 'haute', 'basse', 'neuve'}
# Words of Belgian race names that say what kind of race it is, not which one.
KIND_WORDS = {'dames', 'femmes', 'hommes', 'vrouwen', 'mannen', 'women', 'ladies', 'jeunesse', 'youth', 'souvenir', 'journee', 'cycliste',
              'cycling', 'series', 'course', 'cote', 'cotes', 'criterium', 'classique', 'chrono', 'tijdrijden', 'omloop', 'koers', 'prijs'}


def same_race_and_day(entry, race):
    """The Belgian national calendar names a race by its town ("Jemeppe"), the Walloon one by its title
    ("GP BECCO", JEMEPPE-SUR-MEUSE): juniors of one category do not race twice in a town on a day.
    Two shared name words on that day are the same race too ("LIEGE-BASTOGNE-LIEGE DAMES JUNIORS")."""
    if (race['date'], race.get('enddate') or race['date']) != (entry['date'], entry['enddate'] or entry['date']):
        return False
    if len((distinctive(calendar_key(entry['name'])) & distinctive(calendar_key(race['name']))) - KIND_WORDS) >= 2:
        return True
    def words(text):
        return [word for word in calendar_key(text).split() if len(word) >= 4]
    def towns(place):
        parts = filter(None, (words(part) for part in re.split(r'\s[-–/*]\s|[(),]', place or '')))
        return [set(part[:2] if part[0] in COMMON_TOWN_WORDS else part[:1]) for part in parts]
    def named(record):
        return set(words(f'{record["name"]} {record.get("place") or ""}'))
    return any(town <= named(b) for a, b in ((entry, race), (race, entry)) for town in towns(a.get('place')))


def same_event_id(reader, entry, sex, races_2027):
    """The one race of this season already published under this calendar event number, if any.

    Regional Spanish calendars share the RFEC numbers, so the number is compared
    within the country, for the same junior category and a date within a week. A
    race moved further keeps its number too: then the whole number and the name
    must agree. Numbers given by hand to a transcribed PDF's rows are not the federation's.
    """
    number = str(entry['eventId'])
    same_sex = [r for r in races_2027 if r.get('countryCode') == reader.country and sex in race_sexes(r)]
    found = [r for r in same_sex if str(r.get('officialEventId', '')).endswith('-' + number)
             and abs(_days(r['date'], entry['date'])) <= 7]
    if not found and not number.startswith('pdf'):
        official, key = event_number(reader, number), race_key(reader.country, entry['name'])
        found = [r for r in same_sex if r.get('officialEventId') == official
                 and (race_key(reader.country, r['name']) == key
                      or distinctive(race_key(reader.country, r['name'])) & distinctive(key))]
    return found[0] if len(found) == 1 else None


def event_number(reader, number):
    """The official event ID of a race published from this reader's calendar."""
    return f'{reader.country}-{id_prefix(reader)}-{number}'


class NumberedEntries:
    """The road entries of one calendar by event number, and on how many dates it lists each name."""

    def __init__(self, reader, entries):
        self.reader, self.by_number, self.dates = reader, {}, defaultdict(set)
        for entry in entries:
            if not entry['road'] or entry.get('cancelled'):
                continue
            for number in (entry['eventId'], *entry.get('dayEntries', ())):
                self.by_number[event_number(reader, number)] = entry
            for sex in entry['sexes']:
                self.dates[(race_key(reader.country, entry['name']), sex)].add(entry['date'])

    def lists_elsewhere(self, race, entry, sex):
        """This season's race is in the calendar under its own number on another date than `entry`."""
        own = self.by_number.get(race.get('officialEventId')) if race['date'].startswith(f'{YEAR}-') else None
        return own is not None and own is not entry and own['date'] != entry['date'] and sex in own['sexes']

    def one_date(self, entry, sex):
        return len(self.dates[(race_key(self.reader.country, entry['name']), sex)]) == 1


def moved_edition(reader, entry, sex, found, by_source2026, numbered):
    """The one earlier race of this name, when the calendar moves it more than six weeks.

    Only a full name (a Belgian "STADEN" may be another race of that town), listed on
    one date, with one clear earlier edition and none this season; a calendar without
    categories cannot move a race this far, unless it names the same town too (`moves_in_town`).
    """
    key = race_key(reader.country, entry['name'])
    same_town = getattr(reader, 'moves_in_town', False) and not any(moved(r.get('place'), entry['place']) for r in found)
    if (getattr(reader, 'known_confirmed_only', False) and not same_town) or not numbered.one_date(entry, sex):
        return []
    if len(key.split()) < 3 or not distinctive(key) or any(r['date'].startswith(f'{YEAR}-') for r in found):
        return []
    latest = max((r['date'][:4] for r in found), default='')
    earlier = [r for r in found if r['date'].startswith(latest)]
    if len({r['date'] for r in earlier}) != 1 or any(by_source2026.get(r['id']) for r in earlier):
        return []
    return earlier


def review_entry(entry, sex):
    """The calendar entry behind a review item, so a reviewer sees what was held back."""
    return {'name': entry['name'], 'date': entry['date'], 'enddate': entry.get('enddate'), 'sex': sex,
            'category': entry.get('category', ''), 'eventId': entry['eventId']}


def edition_2027(race, races_2027):
    """This season's edition of last season's race that Young Peloton already lists, if any.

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


def fill_places(confirmed, places, now, history):
    """A race added while its place was still open gets the place once the calendar gives it. Returns the IDs changed."""
    changed = []
    for item in places:
        race = confirmed.get(item['raceId'])
        if not race or race.get('place'):
            continue
        before = dict(race)
        race['place'] = item['place']
        history['changes'].append({'at': now, 'raceId': item['raceId'], 'sourceUrl': item['sourceUrl'],
                                   'adapter': item['adapter'], 'before': before, 'after': dict(race)})
        changed.append(item['raceId'])
    return changed


def tidy_new_races(confirmed, now, history):
    """Correct this season's races that calendars added before the current name rules.

    Only records created from a national calendar as new races are touched: a
    corrected type, or removal of an open race that is not a race at all
    (a non-competitive "marcha"). Returns the IDs changed.
    """
    changed = []
    for rid, race in list(confirmed.items()):
        if not race.get('status', '').startswith(('New race:', 'New open race:', 'New youth race:')):
            continue
        if race.get('openRace') and not_u19(race.get('name', '')):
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


SHARED_NAME = 'several calendar entries share this name; not added'
CADET_WORDS = re.compile(r'\b(?:cadet[ea]?s?|kadete\w*|nieuwelingen)\b')
JUNIOR_IN_NAME = re.compile(r'\bjunior\w*|\bjun\b|\bu ?19\b|\bsub ?-?19\b')


def town(item):
    return normalized(item.get('place') or '')


def is_one_event(items):
    """Numbered days, or one name repeated on consecutive days, are one event."""
    entries = [entry for entry, _, _ in items]
    numbered = (all(DAY_SUFFIX.search(entry['name']) for entry in entries)
                or len({normalized(entry['name']) for entry in entries}) == 1)
    return numbered and all(_days(b['date'], a['enddate'] or a['date']) <= 1 for a, b in zip(entries, entries[1:]))


def series_name(entry):
    """One race of a series that uses one name in every town."""
    return f"{entry['name']} – {entry['place']}"


def not_u19(name):
    """The name shows another age group or another kind of event. A name that also says
    junior ("CADETE Y JUNIOR FEMENINA", "nieuwelingen en junioren — Junioren") is not another age group."""
    text = normalized(name)
    if JUNIOR_IN_NAME.search(text):
        text = CADET_WORDS.sub(' ', text)
    return bool(NOT_U19_NAME.search(text))


def new_races(reader, unknown, races_2027, now, edition, stats, out, numbered, continued=()):
    """New races from calendar entries that match no known race at all.

    `unknown` holds (entry, sex, report label) triples. Numbered days of one
    event on consecutive days ("… DIA 1", "… DIA 2") become one race; a name
    used on separate dates in different towns is one race per town. A race is
    added only with a U19 class or name, a complete date range and no other
    race of this season of the same country and sex that it could duplicate.
    `continued` are the editions of known races this calendar adds now.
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

    def names_juniors(entry, sex):
        return reader.new_race_class(entry, sex) or youth(entry, sex) or (hasattr(reader, 'open_race') and reader.open_race(entry, sex))

    batches = []  # (sex, entries of one race, the name needs its town)
    for (sex, _), items in groups.items():
        if getattr(reader, 'no_categories', False) and not any(names_juniors(entry, sex) for entry, _, _ in items):
            # Most of these are adult races: counted, not listed as missing junior races.
            stats['withoutCategory'] += len(items)
            continue
        # Same-day classes of one event: a junior-only field comes before a youth one.
        items.sort(key=lambda item: (item[0]['date'], youth(item[0], sex)))
        if len(items) == 1 or is_one_event(items):
            batches.append((sex, items, False))
        elif len({entry['date'] for entry, _, _ in items}) == len({town(entry) for entry, _, _ in items} - {''}) == len(items):
            batches.extend((sex, [item], True) for item in items)
        else:
            report(items, SHARED_NAME)
    for sex, items, series in batches:
        numbered_days = len(items) > 1
        first = items[0][0]
        if first['uci']:
            # The UCI junior calendar readers (men and women) own these.
            stats['leftToUciCalendar'] += 1
            continue
        open_race = False
        if not_u19(first['name']):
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
        name = DAY_SUFFIX.sub('', first['name']).strip(' -–') if numbered_days else first['name']
        key = race_key(reader.country, name)
        same_country = [r for r in races_2027 if r.get('countryCode') == reader.country and sex in race_sexes(r)]
        same_name = [r for r in same_country + [r for r in continued if sex in race_sexes(r)]
                     if race_key(reader.country, r['name']) == key]
        others = [r for r in same_name if numbered.lists_elsewhere(r, first, sex)]
        if len(others) < len(same_name):
            stats['matchedExisting2027'] += 1  # added on an earlier run
            continue
        # Rounds of a series published earlier carry their own town in the name.
        others += [r for r in same_country if town(r) and race_key(reader.country, r['name']) != key
                   and race_key(reader.country, r['name']) == race_key(reader.country, series_name({'name': name, 'place': r['place']}))]
        if series or others:
            # The record of a race is its name: a second race of this name needs its town.
            if not town(first) or any(town(r) == town(first) for r in others):
                report(items, SHARED_NAME)
                continue
            name = series_name({**first, 'name': name})
        tokens, place = distinctive(key), normalized(first.get('place') or '')
        twins = [r for r in same_country if _overlaps(r, fields['date'], fields['enddate']) and (
                 tokens & distinctive(race_key(reader.country, r['name'])) or (place and normalized(r.get('place') or '') == place))]
        if twins:
            stats['ambiguous'] += 1
            out['review'].append({'sourceUrl': first['sourceUrl'], 'category': 'identity_conflict',
                                  'reason': f'{reader.name} calendar race may duplicate an existing {YEAR} race; not added',
                                  'raceIds': sorted(r['id'] for r in twins), 'entry': review_entry(first, sex)})
            continue
        kind = first.get('kind') or race_kind(name, fields, numbered_days)
        official = f'{reader.country}-{id_prefix(reader)}-{first["eventId"]}'
        base = {'id': official, 'name': name, 'countryCode': reader.country,
                'country': COUNTRY_NAMES.get(reader.country, reader.country), 'sex': sex, 'type': kind,
                'place': first.get('place') or '', 'region': first.get('region') or '',
                'confirmation': 'U19 confirmed', 'lat': None, 'lon': None, 'precision': '',
                'roadUnconfirmed': 0, 'source2026Id': ''}
        new = edition(base, fields, first['sourceUrl'], now)
        new.update(officialEventId=official,
                   sourceLinks=sorted({entry['sourceUrl'] for entry, _, _ in items} | {first['calendarUrl']}),
                   status=status_text(reader, YOUTH_STATUS if youth_race else OPEN_STATUS if open_race else
                                      CHAMPIONSHIP_STATUS if championship_days(name, fields) else
                                      f'New race: {YEAR} dates published {PUBLISHED_IN}.'))
        if open_race:
            new['openRace'] = 1
        elif youth_race:
            new['openRace'] = 2
        additions.append({'newEdition': new, 'sourceUrl': first['sourceUrl'], 'adapter': reader.adapter})
        stats['newRaces'] += 1
    return additions
