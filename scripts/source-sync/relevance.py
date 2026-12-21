"""Drop stored sources that cannot carry information about a future season.

The archive holds tens of thousands of links collected for finished seasons:
result lists, start lists, PDFs, timing pages, social media posts and event
records whose ID belongs to one season only. The next edition of such a race
gets a new record, which national calendars find. Reading the old links every
day costs hours, produces review noise and can never confirm a date of the season being read.

A rule only names *what kind of link* this is. Whether a dropped link would
have mattered is decided by `protected`, which always wins: anything tied to
a race of this season, carrying its year in the address, discovered from a page
of this season or with any recorded evidence for it stays monitored.
"""
import re
from urllib.parse import urlsplit, parse_qs

from season import PAST_YEARS, YEAR, YEAR_PATTERN

SOCIAL = ('facebook.com', 'instagram.com', 't.me', 'twitter.com', 'x.com', 'youtube.com', 'youtu.be',
          'tiktok.com', 'strava.com', 'linkedin.com', 'vk.com', 'flickr.com')
FILE_SHARING = ('drive.google.com', 'docs.google.com', 'forms.gle', 'dropbox.com', 'wetransfer.com',
                'onedrive.live.com', 's3.amazonaws.com', 'supabase.co')
# Timing and result services publish one page per finished race.
TIMING = ('eqtiming.com', 'raceresult.com', 'sportstiming.dk', 'sportstiming.se', 'chrono.hr',
          'timataka.net', 'becrono.es', 'computerauswertung.at', 'elapse.no', 'tulokset.pyoraily.fi',
          'mylaps.com', 'webscorer.com', 'rangs.lrf.lv')
DOCUMENT = re.compile(r'\.(?:pdf|docx?|xlsx?|pptx?|odt|ods|csv|zip|rar|jpe?g|png|gif|webp)$', re.I)
RESULTS = re.compile(r'(?i)(?:^|[/_.-])(?:results?|uitslag(?:en)?|clasificaci(?:on|ones)|clasificacionprueba|'
                     r'classifica|classement|resultat[s]?|resultados|wyniki|vysledky|ergebnis(?:se|liste)?|'
                     r'tulokset|eredmenyek|rezultati|startlist[e]?|startliste|start-list)(?:$|[/_.-])')
# A date of a finished season in the path: gara_juniores_35577_2026_05_10_..., 20260425_...
PAST = '(?:' + '|'.join(map(str, PAST_YEARS)) + ')'
DATED_PAST = re.compile(rf'(?<!\d){PAST}[-_/]?(?:0[1-9]|1[0-2])[-_/]?(?:0[1-9]|[12]\d|3[01])(?!\d)')
CALENDAR_PATH = re.compile(r'(?i)calend|kalend|event-finder|terminliste')
# The exclusive end of last year's window (interval=2026-01-01/2027-01-01) is not 2027 content.
WINDOW_END = re.compile(rf'{YEAR}-01-01|01(?:/|%2F)01(?:/|%2F){YEAR}')


def mentions_season(url):
    return bool(YEAR_PATTERN.search(WINDOW_END.sub('', url)))


def past_season_calendar(url):
    """A federation calendar view restricted to an earlier season."""
    p = urlsplit(url)
    return bool(CALENDAR_PATH.search(p.path) and re.search(rf'(?<!\d){PAST}(?!\d)', p.query) and not mentions_season(url))


def _host_in(host, suffixes):
    return any(host == s or host.endswith('.' + s) for s in suffixes)


def season_record(url):
    """Event records whose ID or address belongs to one season (not the one being read)."""
    p = urlsplit(url)
    host, path, query = (p.hostname or '').lower(), p.path, parse_qs(p.query)
    if host == 'competitions.ffc.fr' and re.match(rf'/calendrier/competition/(?!{YEAR}/)\d{{4}}/', path):
        return True
    if host == 'www.uci.org' and re.match(rf'/competition-details/(?!{YEAR}/)\d{{4}}/', path):
        return True
    if host == 'www.federciclismo.it' and path.rstrip('/').endswith('/dettaglio-gara'):
        return True
    if host == 'mijn.knwu.nl' and re.fullmatch(r'/calendar/(?:races|events)/\d+/?', path):
        return True
    if host == 'cloud.britishcycling.org.uk' and path.startswith('/events/details/'):
        return True
    if host == 'www.cyclingtimetrials.org.uk' and re.fullmatch(r'/(?:race-details|events)/\d+/?', path):
        return True
    if host.endswith('rad-net.de') and 'ID_Veranstaltung' in query:
        return True
    if host == 'eventmaster.ie' and path.startswith('/event/'):
        return True
    if host == 'prijavim.se' and re.match(r'/(?:results/match|calendar/checkings)/\d+', path):
        return True
    # Federation registration platform used by RFEC and the Spanish regions.
    if re.search(r'/smartweb/(?:inscripciones/|seccion/clasificacionprueba/)', path):
        return True
    if host == 'cycling.vlaanderen':
        method = query.get('method', [''])[0]
        if re.fullmatch(r'races/\d+\.json', method) or path.startswith('/competitie/uitslagen'):
            return True
        if method == 'races.json' and query.get('from_date', [''])[0][:4] not in ('', str(YEAR)):
            return True
    if host == 'cyclingaustria.at' and query.get('option') == ['com_eventsarchiv']:
        return True
    if host == 'www.fcwb.be' and re.fullmatch(rf'\d{{2}}(?!{YEAR})\d{{4}}', query.get('DateEpreuve', [''])[0]):
        return True
    if host == 'www.pzkol.pl' and re.match(r'/kalendarz/\d+,', path):
        return True
    return bool(DATED_PAST.search(path))


def irrelevant_reason(url):
    """Why a link can never hold information about this season, or None to keep it."""
    p = urlsplit(url)
    host = (p.hostname or '').lower()
    if _host_in(host, SOCIAL):
        return 'social_media'
    if _host_in(host, FILE_SHARING):
        return 'file_sharing'
    if _host_in(host, TIMING):
        return 'timing_results'
    if DOCUMENT.search(p.path) or p.path.startswith('/pobierz/'):
        return 'document'
    if RESULTS.search(p.path):
        return 'results_page'
    if season_record(url):
        return 'past_season_record'
    if past_season_calendar(url):
        return 'past_season_calendar'
    return None


def withdrawn_ffc_page(url, entry, record, discovered):
    """An FFC detail page of this season that is gone, linked to no race and never gave
    evidence: the event was withdrawn or renamed on the FFC calendar."""
    record = record or {}
    return (urlsplit(url).hostname == 'competitions.ffc.fr' and url not in discovered
            and not entry.get('races') and record.get('goneRedirect', record.get('goneDays', 0) > 0)
            and not (record.get('observations') or record.get('had2027Evidence') or record.get('ffcDetail')))


def protected(url, entry, record, race_dates, discovered, seeds):
    """Sources that can matter for this season are never dropped by a rule."""
    if url in seeds:
        return True
    if (url in discovered or mentions_season(url)) and not withdrawn_ffc_page(url, entry, record, discovered):
        return True
    if any(race_dates.get(rid, '').startswith(f'{YEAR}-') for rid in entry.get('races', ())):
        return True
    record = record or {}
    return bool(record.get('observations') or record.get('had2027Evidence') or record.get('targetYearEvidence')
                or record.get('ffcDetail') or record.get('uciDetail') or record.get('ffcCalendarEntries')
                or (record.get('pdfEvidence') or {}).get('has2027'))


def prune(registry, previous_sources, race_dates, discovered=(), seeds=(), gone=()):
    """Remove irrelevant sources from the registry in place; return counts and samples.

    `gone` holds sources that failed permanently on several consecutive checks
    (404/410, unknown domain, redirect to a home or error page).
    """
    from collections import Counter, defaultdict
    reasons, hosts, samples = Counter(), defaultdict(Counter), defaultdict(list)
    gone = set(gone)
    for url in list(registry):
        reason = irrelevant_reason(url) or ('gone' if url in gone else None)
        if not reason or protected(url, registry[url], previous_sources.get(url), race_dates,
                                   set(discovered), set(seeds)):
            continue
        del registry[url]
        reasons[reason] += 1
        host = urlsplit(url).hostname or 'unknown'
        hosts[host][reason] += 1
        if len(samples[reason]) < 5:
            samples[reason].append(url)
    top_hosts = sorted(({'host': h, 'dropped': sum(c.values()), 'reasons': dict(sorted(c.items()))}
                        for h, c in hosts.items()), key=lambda r: (-r['dropped'], r['host']))
    return {'droppedSources': sum(reasons.values()), 'byReason': dict(sorted(reasons.items())),
            'topHosts': top_hosts[:25], 'samples': {k: v for k, v in sorted(samples.items())}}
