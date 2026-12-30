#!/usr/bin/env python3
"""Read every distinct stored source, update supported fields, publish audit data.
No API credentials are needed for crawling. Publishing is a separate workflow step.
"""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
import time
from urllib.parse import urlsplit
from confirmations import dates_only, edition, identity, repair_empty_text, CALENDAR, CALENDAR_WJ
from uci_discovery import (calendar_entries, matching_2026_edition, confirmed_uci_detail, edition_from_uci_calendar,
                           women_race_known)
from core import canonical, Page, normalized
from catalogue import linked_source_catalogue, excel_result_sources
from transport import Fetcher, DeferredSource, moved_resource, gone_redirect
from discovery import edition_links
from federation_calendar import year_date_strings, calendar_seeds, FFCCalendar, calendar_links, has_2027_dates, has_year_dates, calendar_date_evidence, ffc_calendar_empty
from pdf_evidence import pdf_evidence
from season import (YEAR, PAST_YEARS, CONFIRMED, UCI_ID, UCI_DETAIL, YEAR_PATTERN, in_season, published_editions,
                    latest_editions, carried_state)
from conflicts import reconcile
from edition_links import link_editions
from ffc_discovery import event_id as ffc_event_id, calendar_entries as ffc_entries, detail as ffc_detail, non_junior_detail, follow_open_race, is_other_event, nearest_edition
from confirmations import edition as new_edition
from calendar_changes import apply_cancellations
from locations import ffc_points, locate
from national_calendars import read_calendars, fetch_details, plan as national_plan, covered as national_reader_for, calendar_event_page, event_sources, READERS as NATIONAL_READERS, fill_places, tidy_new_races, edition_2027
from relevance import prune, protected

from reporting import (review_category, coverage, review_reasons, review_issue, legacy_review_reasons, host_summaries,
                       apply_decisions, review_delta)
from scheduling import (had_2027_evidence, is_cold, settled_open_race, cold_due, parked_hosts, choose_probes,
                        update_host_blocks, update_failure_streak, failing_weekly, failing_due, is_settled,
                        settled_entry_changed, GONE_AFTER_DAYS)

ROOT = Path(__file__).resolve().parents[2]
READER_VERSION = 11
MAX_DISCOVERED_PER_RUN = 200
DECISIONS = Path(__file__).resolve().parent / 'data' / 'review-decisions.json'


def read_json(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def load_races():
    folder = ROOT / 'public/data/2026'
    manifest = read_json(folder / 'manifest.json', {})
    races = [dict(zip(manifest['fields'], row)) for part in manifest['parts'] for row in read_json(folder / part, [])]
    # The UCI calendar bundled with the website covers its first season only.
    text = (ROOT / 'src/lib/uci-2027.ts').read_text()
    races += json.loads(text.split('= ', 1)[1].rsplit(';', 1)[0])
    if len({r['id'] for r in races}) != len(races):
        raise ValueError('Duplicate race IDs')
    return races



UNCONFIRMED = f'{YEAR} date found but U19 eligibility needs confirmation'


def _canonical_or_none(value):
    try:
        return canonical(value) if value else None
    except ValueError:
        return None


def run(args):
    started = time.monotonic()
    now = dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00', 'Z')
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    previous = carried_state(read_json(out / 'state.json', {'sources': {}}))
    old_overlay = read_json(out / 'overrides.json', {'schemaVersion': 1, 'races': {}})
    overlay = json.loads(json.dumps(old_overlay))
    history = read_json(out / 'history.json', {'changes': []})
    previous_review = read_json(out / 'report.json', {}).get('review', [])
    races = load_races()
    confirmed = overlay.setdefault(CONFIRMED, {})
    bundled_ids = {r['id'] for r in races}
    races = latest_editions(races + [r for r in published_editions(overlay) if r['id'] not in bundled_ids], identity)
    by_id = {r['id']: {**r, **overlay['races'].get(r['id'], {}).get('fields', {})} for r in races}
    known_2027 = {}
    by_identity, by_official_id = {}, {}
    for race in by_id.values():
        if not race.get('duplicate') and race.get('state') != 'merged':
            by_identity.setdefault(identity(race), []).append(race)
        if race.get('officialEventId') and in_season(race):  # federations number events per season
            by_official_id.setdefault(race['officialEventId'], []).append(race)
        if in_season(race):
            known_2027.setdefault(identity(race), []).append(race)
    registry = {}
    invalid = []
    for r in races:
        for field in ('sourceUrl', 'proofUrl', 'resultUrl'):
            if not r.get(field):
                continue
            try:
                url = canonical(r[field])
            except ValueError:
                invalid.append({'raceId': r['id'], 'field': field})
                continue
            entry = registry.setdefault(url, {'races': set(), 'primary': set(), 'secondary': set()})
            entry['races'].add(r['id'])
            if r.get('state') != 'merged' and not r.get('duplicate'):
                if field == 'sourceUrl':
                    entry['primary'].add(r['id'])
                else:
                    entry['secondary'].add(r['id'])
    # The website's generated archive also stores additional official sources.
    # Scan these sources daily too. Secondary links cannot independently assert
    # new editions without one unambiguous structured Event and matching ID/name.
    catalog, link_metrics = linked_source_catalogue(races)
    imported_excel = excel_result_sources()
    catalog_count = 0
    unmapped_excel_ids = set(imported_excel) - set(by_id)
    imported_pairs = sum(map(len, imported_excel.values()))
    for rid, links in catalog.items():
        if args.fixtures:
            if rid not in by_id:
                continue
        # Check URLs even when an archival race ID was merged or excluded.
        # Never use such orphaned links to alter a race without a matching ID.
        for original in links:
            try:
                url = canonical(original)
            except ValueError:
                invalid.append({'raceId': rid, 'field': 'catalogue'})
                continue
            entry = registry.setdefault(url, {'races': set(), 'primary': set(), 'secondary': set()})
            entry['races'].add(rid)
            if rid in by_id:
                entry['secondary'].add(rid)
            catalog_count += 1
    print(json.dumps({**link_metrics,'catalogueRaces':len(catalog),'catalogueLinks':catalog_count,'uniqueSources':len(registry),
        'excelRows':28975,'excelUniquePairs':imported_pairs,'excelRaceIds':len(imported_excel),
        'excelUnmappedRaceIds':len(unmapped_excel_ids)}),flush=True)
    # Query the federation's documented date filters instead of guessing edition URLs.
    # These 27 small windows cover the complete road calendar of the season.
    federation_seeds = list(calendar_seeds()) if not args.fixtures and any(r.get('countryCode') == 'FR' for r in races) else []
    for url in federation_seeds:
        registry.setdefault(url, {'races': set(), 'primary': set(), 'secondary': set()})
    # User-requested Swedish calendar: monitor availability without treating
    # a generic landing page as verified evidence for any individual race.
    if not args.fixtures and any(r.get('countryCode') == 'SE' for r in races):
        registry.setdefault('https://swecyclingonline.se/', {'races': set(), 'primary': set(), 'secondary': set()})
    known_names = {}
    for race in races:
        known_names.setdefault(normalized(race['name']), []).append(race)
    # Revisit verified discovery links on every run, including when the parent returns 304.
    # An FFC detail page linked to no race that has been gone for several checks was
    # withdrawn or renamed on the FFC calendar (which lists the new page): stop it.
    discovery_registry = {url: evidence for url, evidence in previous.get('discoveredSources', {}).items()
                          if not (url in previous.get('goneSources', {}) and not evidence.get('raceIds')
                                  and urlsplit(url).hostname == 'competitions.ffc.fr')}
    for url, evidence in discovery_registry.items():
        try:
            if canonical(url) != url or canonical(evidence['parent']) not in registry:
                continue
            if urlsplit(url).netloc != urlsplit(evidence['parent']).netloc:
                continue
            ids = set(evidence['raceIds']) & set(by_id)
            if ids or (evidence.get('federationCandidate') and urlsplit(url).hostname == 'competitions.ffc.fr'):
                registry.setdefault(url, {'races': set(), 'primary': set(), 'secondary': set()})['primary'].update(ids)
                registry[url]['races'].update(ids)
        except (ValueError, KeyError, TypeError):
            continue
    # Result lists, documents, timing/social pages and past-season event records
    # can never confirm a date of this season; their next editions come from national calendars.
    seeds = set(federation_seeds) | {'https://swecyclingonline.se/'}
    gone_sources = dict(previous.get('goneSources', {}))
    race_dates = {rid: race['date'] for rid, race in by_id.items()}
    cleanup = prune(registry, previous.get('sources', {}), race_dates, discovery_registry, seeds, gone_sources)
    print(json.dumps({'sourceCleanup': {k: v for k, v in cleanup.items() if k != 'samples'}}), flush=True)
    priority = [u for u in registry if YEAR_PATTERN.search(u) or any(in_season(by_id.get(i, {})) for i in registry[u]['races'])]
    # Sources that can affect this season run daily. Sources whose last full read
    # found no evidence for it rotate weekly; hosts denying access for several
    # consecutive days are parked and probed weekly. --full disables both.
    today = dt.date.fromisoformat(now[:10])
    tiered = not args.fixtures and not getattr(args, 'full', False)
    previous_sources = previous.get('sources', {})
    host_blocks = previous.get('hostBlocks', {})
    parked = parked_hosts(host_blocks) if tiered else set()
    probes = choose_probes(sorted(registry), previous_sources, parked, host_blocks, today)
    always_daily = set(priority) | set(discovery_registry) | set(federation_seeds)
    skipped, settled = {}, {}
    for u in registry:
        host = urlsplit(u).hostname
        if not args.fixtures and calendar_event_page(u):
            # The national calendar read below gives this event's dates and categories.
            skipped[u] = 'nationalCalendarEvent'
        elif host in parked:
            if probes.get(host) != u:
                skipped[u] = 'parkedHost'
            # The weekly probe is always sent, even if the rotation would skip it.
        elif (tiered and is_settled(previous_sources.get(u), READER_VERSION) and not cold_due(u, previous_sources[u], today)
              and not any(in_season(by_id.get(i, {})) for i in registry[u]['races'])):
            skipped[u] = 'notDueToday'
            settled[u] = previous_sources[u]['ffcNonJunior']
        elif (tiered and (race := settled_open_race(previous_sources.get(u), READER_VERSION))
              and not cold_due(u, previous_sources[u], today)):
            skipped[u] = 'notDueToday'
            settled[u] = race
        elif (tiered and u not in always_daily and is_cold(previous_sources.get(u), READER_VERSION)
              and not cold_due(u, previous_sources[u], today)):
            skipped[u] = 'notDueToday'
        elif (tiered and u not in always_daily and failing_weekly(previous_sources.get(u))
              and not failing_due(u, previous_sources[u], today)):
            # Failed on several consecutive days: retried weekly, reported once.
            skipped[u] = 'failingWeekly'
    # Interleave hosts so thousands of one federation's pages don't block all workers.
    from collections import defaultdict, deque
    groups = defaultdict(deque)
    for u in sorted(registry):
        if u not in skipped:
            groups[urlsplit(u).hostname].append(u)
    urls = [u for u in priority if u not in skipped]
    priority = set(priority)
    while groups:
        for host in list(groups):
            u = groups[host].popleft()
            if u not in priority:
                urls.append(u)
            if not groups[host]:
                del groups[host]
    if args.limit:
        urls = urls[:args.limit]
    fetcher = Fetcher()
    fetcher.cooldowns = {host: until for host, until in previous.get('hostCooldowns', {}).items()
                         if isinstance(until, (int, float)) and until > time.time()}
    # Dropped sources leave the state too, so it only describes monitored links.
    state = {'schemaVersion': 1, 'season': YEAR, 'sources': {u: rec for u, rec in previous.get('sources', {}).items() if u in registry},
             'discoveredSources': dict(discovery_registry)}
    proposed = []
    new_editions = []
    counts = {**link_metrics,'excelSourceRows':28975,'excelUniquePairs':imported_pairs,
              'excelRaceIds':len(imported_excel),'excelUnmappedRaceIds':len(unmapped_excel_ids),
              'catalogueRaces':len(catalog),'catalogueLinks':catalog_count,'totalSources': len(registry), 'attempted': 0, 'successful': 0, 'errors': 0, 'supportedSources': 0, 'changedSources': 0, 'needsReview': 0, 'updatedRaces': 0, 'deferred': 0, 'notModified': 0, 'historicalSources': 0, 'discovered2027Sources': 0}
    counts['droppedSources'] = cleanup['droppedSources']
    counts['sourceCleanup'] = {k: cleanup[k] for k in ('byReason', 'topHosts')}
    counts['notDueToday'] = sum(reason == 'notDueToday' for reason in skipped.values())
    counts['parkedHostSources'] = sum(reason == 'parkedHost' for reason in skipped.values())
    counts['nationalCalendarEventPages'] = sum(reason == 'nationalCalendarEvent' for reason in skipped.values())
    counts['scheduledSources'] = len(urls)
    review = []
    fixtures = Path(args.fixtures) if args.fixtures else None

    def interpret_observation(rid, observed, url):
        race = by_id[rid]
        fields = observed['fields']
        targets = [race] if in_season(race) else known_2027.get(identity(race), [])
        if len(targets) > 1:
            raise ValueError(f'Ambiguous existing {YEAR} identity')
        if targets:
            target = targets[0]
            changes = []
            if any(target.get(k) != v for k, v in fields.items()):
                changes.append({'raceId': target['id'], 'fields': fields, 'sourceUrl': url,
                                'adapter': observed['adapter'], 'previousFields': {k: target[k] for k in fields}})
            return changes, {**observed, 'targetRaceId': target['id']}
        if race.get('bucket', 'confirmed') != 'confirmed':
            raise ValueError(UNCONFIRMED)
        return [{'newEdition': edition(race, fields, url, now), 'sourceUrl': url, 'adapter': observed['adapter']}], observed

    uci_responses = {}

    def check(url):
        prev = previous.get('sources', {}).get(url, {})
        record = {**prev, 'observations': dict(prev.get('observations', {})), 'lastAttemptAt': now}
        candidates = []
        try:
            if fixtures:
                fixture = fixtures / (hashlib.sha256(url.encode()).hexdigest() + '.html')
                if not fixture.exists():
                    raise ValueError('No test fixture for source')
                result = {'body': fixture.read_bytes(), 'contentType': 'text/html', 'finalUrl': url, 'redirectedHost': False, 'httpStatus': 200}
            else:
                # Only FFC event detail parsing changed since V9.
                compatible = prev.get("readerVersion") == READER_VERSION or (
                    prev.get("readerVersion") == 9 and not ffc_event_id(url)
                )
                result = fetcher.get(url, prev if compatible else {})
            if url.startswith(UCI_DETAIL):
                uci_responses[url] = dict(result)
            if result.get('notModified'):
                # 304 means the previous successful representation is still current,
                # not that an unsupported page has suddenly been parsed.
                if not prev.get('hash'):
                    raise ValueError('304 without a prior successful baseline')
                record.update(status='ok', lastCheckedAt=now, httpStatus=304, changed=False, notModified=True)
                record.pop('error', None)
                record.pop('goneRedirect', None)
                # Cached evidence must be compared again after a previously blocked conflict.
                updates = []
                for rid, observed in prev.get('observations', {}).items():
                    if rid in by_id:
                        changes, evidence = interpret_observation(rid, observed, url)
                        updates.extend(changes)
                        record.setdefault('observations', {})[rid] = evidence
                # An unchanged representation keeps its last reasons; legacy records
                # are reclassified rather than staying flagged indefinitely.
                reasons = prev['reviewReasons'] if 'reviewReasons' in prev else legacy_review_reasons(prev)
                record.pop('hadTargetEvidence', None)
                record.update(reviewReasons=reasons, needsReview=bool(reasons), had2027Evidence=had_2027_evidence(prev))
                return url, record, updates, review_issue(url, reasons), [tuple(item) for item in prev.get('discoveryCandidates', [])]
            record.pop('uciDetail', None)
            record.pop('ffcDetail', None)
            record.pop('ffcNonJunior', None)
            record.pop('ffcCalendarEmpty', None)
            # A redirect that kept the resource (domain migration, same-depth move
            # on the same site) is read at its new location; others stay review.
            moved = bool(result['redirectedHost']) and moved_resource(url, result.get('finalUrl', url))
            read_url = result['finalUrl'] if moved else url
            unread_redirect = bool(result['redirectedHost']) and not moved
            if moved:
                record['movedTo'] = read_url
            else:
                record.pop('movedTo', None)
            gone = unread_redirect and gone_redirect(url, result.get('finalUrl', url))
            if gone:
                record['goneRedirect'] = True
            else:
                record.pop('goneRedirect', None)
            body = result.pop('body')
            raw_hash = hashlib.sha256(body).hexdigest()
            decoded = body.decode('utf-8', errors='replace')
            page_hash = raw_hash
            page = None
            if 'html' in result['contentType']:
                page = Page(decoded)
                if urlsplit(read_url).hostname == 'competitions.ffc.fr' and urlsplit(read_url).path.rstrip('/') == '/calendrier':
                    page.ffc_calendar = FFCCalendar(decoded).entries
                # Exclude scripts/tokens and style churn from unsupported-page notices.
                page_hash = hashlib.sha256(('\n'.join(page.lines) + json.dumps(page.ld, sort_keys=True) + json.dumps(page.props, sort_keys=True)).encode()).hexdigest()
            if result['contentType'] == 'application/pdf':
                try:
                    evidence = pdf_evidence(body)
                except ValueError as error:
                    evidence = {'has2027': False, 'snippets': [], 'publication': 'manual-review-only', 'error': str(error)}
                # PDFs never publish; only those mentioning the season are worth a reviewer's time.
                reasons = ['pdf_2027_review'] if evidence['has2027'] else []
                record.pop('hadTargetEvidence', None)
                record.update(result, readerVersion=READER_VERSION, hash=raw_hash, rawHash=raw_hash,
                              status='ok', lastCheckedAt=now, observations={}, supportedRecords=0,
                              notModified=False, changed=False, needsReview=bool(reasons), reviewReasons=reasons,
                              pdfEvidence=evidence, targetYearEvidence=evidence['has2027'], had2027Evidence=False)
                issue = review_issue(url, reasons)
                if issue:
                    issue['pdfEvidence'] = evidence
                return url, record, [], issue, []
            observations = {}
            updates, parse_errors = [], []
            supported = 0
            if not unread_redirect:
                # Shared calendar URLs cannot safely identify individual subraces
                # unless the reader itself verifies a stable ID.
                # Result and eligibility links may also publish structured new
                # editions. Only process secondary URLs with explicit Schema.org
                # data; broad result lists and plain-text year mentions do not qualify.
                secondary = (registry[url]['secondary'] - registry[url]['primary']) if (page is not None and has_2027_dates(page) and
                    ('application/ld+json' in decoded.lower() or urlsplit(read_url).hostname in ('competitions.ffc.fr', 'www.federciclismo.it'))) else set()
                for rid in sorted(registry[url]['primary'] | secondary):
                    race = by_id[rid]
                    try:
                        observed = dates_only(decoded, result['contentType'], race, read_url, page=page,
                                              linked_edition=url in state['discoveredSources'])
                        if observed:
                            supported += 1
                            changes, evidence = interpret_observation(rid, observed, url)
                            updates.extend(changes)
                            observations[rid] = evidence
                    except (ValueError, KeyError, TypeError) as e:
                        parse_errors.append({'raceId': rid, 'reason': str(e)[:200]})
            record['ffcCalendarEntries'] = []
            if page is not None and not unread_redirect:
                record['ffcCalendarEntries'] = ffc_entries(page, read_url)
                if not record['ffcCalendarEntries'] and ffc_calendar_empty(page, read_url):
                    record['ffcCalendarEmpty'] = True
                try:
                    record['ffcDetail'] = ffc_detail(page, read_url, now)
                    record['ffcNonJunior'] = non_junior_detail(page, read_url) if not record['ffcDetail'] else None
                    if record['ffcDetail']:
                        supported = max(1, supported)
                        # The event page itself states the field, whatever is known of last season's race.
                        parse_errors = [error for error in parse_errors if error['reason'] != UNCONFIRMED]
                except (ValueError, KeyError, TypeError) as e:
                    parse_errors.append({'reason': str(e)[:200]})
                candidates.extend(calendar_links(page, read_url, known_names))
                for rid in sorted(registry[url]['primary']):
                    if rid in by_id:
                        candidates.extend((link, rid) for link in edition_links(page, by_id[rid], read_url))
                candidates.extend((entry['sourceUrl'], None) for entry in record['ffcCalendarEntries'])
            record['calendarDateEvidence'] = calendar_date_evidence(page, read_url) if page is not None else {}
            record['discoveryCandidates'] = [list(item) for item in dict.fromkeys(candidates)][:500]
            for missing_id in sorted(set(prev.get('observations', {})) - set(observations)):
                parse_errors.append({'raceId': missing_id, 'reason': f'Previously supported {YEAR} evidence is no longer present'})
            target_year = bool(page is not None and has_2027_dates(page))
            record['dates2027'] = year_date_strings(page, YEAR) if target_year else []
            had_target_evidence = had_2027_evidence(prev)
            historical = bool(page is not None and any(re.search(rf'(?<!\d){year}(?!\d)', url) or has_year_dates(page, year) for year in PAST_YEARS)
                              and not target_year and not supported and not had_target_evidence)
            changed = bool(prev.get('hash') and prev['hash'] != page_hash)
            if historical:
                changed = False
            if supported:
                # For supported readers, actual field changes are the meaningful signal.
                changed = bool(updates or parse_errors)
            # An explicitly empty FFC search window is a complete read, not a gap.
            calendar_read = bool(record['ffcCalendarEntries'] or record.get('ffcCalendarEmpty'))
            if calendar_read:
                changed = False
            # Reasons are recomputed from this read; nothing stays flagged merely
            # because it was flagged before. A changed page without evidence for this
            # season is not a review item. Lost validated evidence always is.
            reasons = [] if calendar_read else review_reasons(
                target_year=target_year, supported=bool(supported), parse_errors=bool(parse_errors),
                redirected=unread_redirect, had_2027=had_target_evidence, gone=gone)
            linked_2027 = [by_id[rid] for rid in registry[url]['races'] if in_season(by_id.get(rid, {}))]
            known_edition = bool(linked_2027)
            if record.get('ffcNonJunior') and linked_2027 and not any(
                    _canonical_or_none(race.get(key)) == url for race in linked_2027 for key in ('sourceUrl', 'updateSourceUrl')):
                # A non-U19 sibling event (elite Chrono des Nations next to the junior one)
                # linked by name to a junior race that is verified from its own page.
                known_edition = False
            if record.get('ffcNonJunior') and not (known_edition or supported or parse_errors or had_target_evidence or prev.get('ffcDetail')):
                reasons = []
                changed = False
            record.pop('hadTargetEvidence', None)
            record.update(result, readerVersion=READER_VERSION, historicalOnly=historical, targetYearEvidence=target_year, had2027Evidence=bool(had_target_evidence or observations), notModified=False, hash=page_hash, rawHash=raw_hash, status='ok', lastCheckedAt=now, observations=observations, supportedRecords=supported, changed=changed, needsReview=bool(reasons), reviewReasons=reasons)
            for key in ('error',):
                record.pop(key, None)
            return url, record, updates, review_issue(url, reasons, parse_errors), candidates
        except Exception as e:
            if url.startswith(UCI_DETAIL):
                uci_responses[url] = e
            # A fetch failure is never an event cancellation or a deletion.
            record.pop('goneRedirect', None)
            record.update(status='deferred' if isinstance(e, DeferredSource) else 'error', error=str(e)[:250],
                          httpStatus=getattr(e, 'code', None), changed=False, notModified=False)
            return url, record, [], {'sourceUrl': url, 'reason': record['error'], 'deferred': isinstance(e, DeferredSource)}, []

    discovered = {}
    promoted = set()

    def collect(results):
        for url, record, updates, issue, candidates in results:
            update_failure_streak(record, previous_sources.get(url, {}), today)
            state['sources'][url] = record
            counts['attempted'] += 1
            counts['successful' if record['status'] == 'ok' else 'deferred' if record['status'] == 'deferred' else 'errors'] += 1
            counts['notModified'] += int(record.get('notModified', False))
            counts['historicalSources'] += int(record['status'] == 'ok' and record.get('historicalOnly', False))
            counts['supportedSources'] += int(record['status'] == 'ok' and record.get('supportedRecords', 0) > 0)
            counts['changedSources'] += int(record.get('changed', False))
            if issue:
                review.append(issue)
            new_editions.extend(p for p in updates if 'newEdition' in p)
            proposed.extend(p for p in updates if 'newEdition' not in p)
            for child, rid in candidates:
                if skipped.get(child) == 'notDueToday' and (
                        child not in settled or settled_entry_changed(record, child, settled[child])):
                    # A fresh link from a checked page makes a cold source relevant today;
                    # an FFC event of another class only when its calendar entry changed.
                    promoted.add(child)
                if child in registry:
                    if rid is not None and rid not in registry[child]['primary']:
                        entry = state['discoveredSources'].setdefault(child, {'parent': url, 'raceIds': []})
                        entry['raceIds'] = sorted(set(entry['raceIds']) | {rid})
                    continue
                if child not in discovered and len(discovered) >= MAX_DISCOVERED_PER_RUN:
                    continue
                if not args.fixtures and calendar_event_page(child):
                    continue
                entry = discovered.setdefault(child, {'races': set(), 'primary': set(), 'secondary': set(), 'parent': url})
                if rid is not None:
                    entry['races'].add(rid)
                    entry['primary'].add(rid)
            if counts['attempted'] % 100 == 0:
                print(json.dumps(counts), flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        collect(pool.map(check, urls))
        # One discovery hop only, with a hard daily budget and the same strict readers.
        if not args.limit:
            children = list(discovered)
            for url in children:
                entry = discovered[url]
                registry[url] = entry
                state['discoveredSources'][url] = {'parent': entry['parent'], 'raceIds': sorted(entry['races']), 'federationCandidate': not entry['races']}
            counts['discovered2027Sources'] = len(children)
            counts['totalSources'] = len(registry)
            # Rotation-skipped sources linked from today's pages are checked now.
            for url in promoted:
                skipped.pop(url, None)
            counts['promotedFromRotation'] = len(promoted)
            counts['notDueToday'] -= len(promoted)
            collect(pool.map(check, children + sorted(promoted - set(children))))

    # Sources gone on several consecutive checks leave monitoring from the next
    # run; prune() keeps those that can still matter for this season (they stay in review).
    for url, rec in state['sources'].items():
        if rec.get('lastAttemptAt') == now and rec.get('goneDays', 0) >= GONE_AFTER_DAYS and url not in gone_sources:
            gone_sources[url] = {'since': rec.get('failingSince'),
                                 'reason': 'redirects to a home or error page' if rec.get('goneRedirect')
                                 else str(rec.get('error') or '')[:120]}
    state['goneSources'] = gone_sources

    # All calendar/detail requests share the registry and bounded discovery pool.
    # On 304 the validated fields and calendar identities remain available; only
    # representations successfully checked in THIS run can authorize publication.
    current_sources = {url: rec for url, rec in state['sources'].items()
                       if rec.get('status') == 'ok' and rec.get('lastCheckedAt') == now}
    ffc_candidates = {}
    for parent, rec in current_sources.items():
        for candidate in rec.get('ffcCalendarEntries', []):
            ffc_candidates.setdefault(candidate['sourceUrl'], []).append((parent, candidate))
    counts['official2027CalendarEntriesDiscovered'] = len(ffc_candidates)
    counts['calendarEntriesMatchedToKnownRace'] = 0
    counts['federationDetailPagesVerified'] = 0
    counts['duplicatesSkipped'] = 0
    counts['ffcNonJuniorEntries'] = 0
    counts['ffcEntriesAwaitingVerification'] = 0
    # Source-level review items, so one FFC event page is reported once.
    source_issues = {item['sourceUrl']: item for item in review if item.get('reasons')}
    published_by_url = {}
    for race in by_id.values():
        if in_season(race):
            for key in ('sourceUrl', 'updateSourceUrl'):
                link = _canonical_or_none(race.get(key))
                if link and race['id'] not in published_by_url.setdefault(link, []):
                    published_by_url[link].append(race['id'])
    weekly = {url for url in settled if url in skipped}
    counts['ffcOpenRecheckedWeekly'] = sum(bool(state['sources'].get(url, {}).get('ffcDetail')) for url in weekly)
    counts['ffcNonJuniorRecheckedWeekly'] = len(weekly) - counts['ffcOpenRecheckedWeekly']
    counts['ffcOpenRaces'] = counts['ffcOpenSharedNames'] = 0
    open_editions = []
    for url, candidates in ffc_candidates.items():
        details = current_sources.get(url, {}).get('ffcDetail')
        if not details and url in weekly and state['sources'].get(url, {}).get('ffcDetail'):
            # An open race read within the last week; the calendar still agrees with it.
            counts['ffcOpenRaces'] += 1
            continue
        if not details:
            # An unchanged event of another class was read within the last week.
            rec = state['sources'].get(url, {}) if url in settled and url in skipped else current_sources.get(url, {})
            excluded = rec.get('ffcNonJunior')
            if excluded and not rec.get('needsReview') and all(
                    normalized(candidate['name']) == normalized(excluded['name']) and
                    candidate['eventId'] == excluded['eventId'] for _, candidate in candidates):
                counts['ffcNonJuniorEntries'] += 1
                continue
            counts['ffcEntriesAwaitingVerification'] += 1
            # Missing detail is not conflicting identity or proof of eligibility.
            item = {'sourceUrl': url, 'reason': 'FFC calendar entry awaits unambiguous U19 road detail verification',
                    'category': 'eligibility_unverified' if rec else 'detail_unavailable'}
            # A page that already backs a published race needs a different decision:
            # keep or withdraw that race, not "add it".
            published = published_by_url.get(url)
            if published:
                item['reason'] = (f'Published {YEAR} race: today the FFC detail page does not unambiguously confirm '
                                  'a U19 road field (mixed or changed categories); check whether to keep it')
                item['raceIds'] = published
            # "Dates but no reader" says the same thing less precisely: merge it.
            own = source_issues.get(url)
            if own is not None and own.get('category') == 'needs_reader_2027':
                review.remove(own)
                item['reasons'] = [item['category'], *(r for r in own['reasons'] if r != 'needs_reader_2027')]
            review.append(item)
            continue
        if any(normalized(candidate['name']) != normalized(details['name']) or
               'FR-FFC-' + candidate['eventId'] != details['officialEventId'] for _, candidate in candidates):
            review.append({'sourceUrl': url, 'reason': 'Conflicting FFC calendar/detail event identity'})
            continue
        counts['federationDetailPagesVerified'] += 1
        opened = bool(details.get('openRace'))
        counts['ffcOpenRaces'] += opened
        if opened:
            follow_open_race(details, confirmed, by_id, by_identity, by_official_id, history, url, now)
        matches = by_identity.get(identity(details), [])
        if matches:
            counts['calendarEntriesMatchedToKnownRace'] += 1
        # A reused stable event ID with a changed identity is not a new race.
        stable = by_official_id.get(details['officialEventId'], [])
        if any(identity(r) != identity(details) for r in stable):
            review.append({'sourceUrl': url, 'reason': 'Conflicting FFC stable event identity'})
            continue
        existing = [r for r in matches if in_season(r)]
        if opened and existing and all(is_other_event(r, details) for r in existing):
            # Another event of that name is listed; the website shows a name once.
            counts['ffcOpenSharedNames'] += 1
            continue
        fields = {k: details[k] for k in ('date', 'enddate')}
        if len(existing) > 1:
            review.append({'sourceUrl': url, 'reason': 'Ambiguous existing FFC race identity'})
            continue
        if existing:
            target = existing[0]
            if target.get('officialEventId') and target['officialEventId'] != details['officialEventId']:
                review.append({'sourceUrl': url, 'reason': 'Conflicting official IDs for duplicate FFC event identity'})
                counts['duplicatesSkipped'] += 1
                continue
            if details.get('openRace') and target['id'] in confirmed and not confirmed[target['id']].get('openRace'):
                # The FFC page shows an open field: label the published race instead of questioning it.
                before = dict(confirmed[target['id']])
                confirmed[target['id']].update(openRace=1, status=details['status'])
                history['changes'].append({'at': now, 'raceId': target['id'], 'sourceUrl': url,
                                           'adapter': 'ffc-calendar-and-detail-v1', 'before': before,
                                           'after': confirmed[target['id']]})
            # Reuse normal observation/conflict handling for an existing edition.
            observed = {'fields': fields, 'adapter': 'ffc-calendar-and-detail-v1'}
            changes, evidence = interpret_observation(target['id'], observed, url)
            proposed.extend(change for change in changes if not any(
                p['raceId'] == change['raceId'] and p['fields'] == change['fields'] and p['sourceUrl'] == url for p in proposed))
            current_sources[url].setdefault('observations', {})[target['id']] = evidence
            current_sources[url]['supportedRecords'] = max(1, current_sources[url].get('supportedRecords', 0))
            counts['duplicatesSkipped'] += 1
            continue
        originals = [r for r in matches if not in_season(r)]
        if opened:
            originals = nearest_edition(originals, details['date'])
        if len(originals) > 1:
            review.append({'sourceUrl': url, 'reason': 'Ambiguous known FFC race identity'})
            continue
        entry = {**details, 'sourceUpdatedAt': now,
                 'source2026Id': originals[0]['id'] if originals else '',
                 'sourceLinks': sorted({url, *(parent for parent, _ in candidates)})}
        (open_editions if opened else new_editions).append(
            {'newEdition': entry, 'sourceUrl': url, 'adapter': 'ffc-calendar-and-detail-v1'})
    names = {item['newEdition']['id'] for item in new_editions}
    for item in sorted(open_editions, key=lambda x: (x['newEdition']['date'], x['sourceUrl'])):
        # The ID comes from the name: a junior race goes first, then the earliest open race.
        if item['newEdition']['id'] in names:
            counts['ffcOpenSharedNames'] += 1
            continue
        names.add(item['newEdition']['id'])
        new_editions.append(item)

    calendar_verified = []
    championships_verified = set()
    if not fixtures and not args.limit:
        counts.update(calendarCandidates2027=0, calendarVerified2027=0, calendarNewCandidates2027=0,
                      calendarKnownFromNationalCalendar=0, calendarChecked=True)
        men_ids = set()
        for category, calendar_url in (('MJ', CALENDAR), ('WJ', CALENDAR_WJ)):
            try:
                response = fetcher.get(calendar_url, {})
                candidates = calendar_entries(json.loads(response['body']), category, men_ids)
                if category == 'MJ':
                    men_ids = {c['id'] for c in candidates}
                counts['calendarCandidates2027'] += len(candidates)
                detail_key = 'uciDetail' if category == 'MJ' else 'uciDetail' + category
                for candidate in candidates:
                    rid = candidate['id']
                    base = re.match(UCI_ID + r'\d+', rid).group(0)
                    members = [race for known, race in by_id.items() if base not in by_id and known.startswith(base + '-')]
                    if members:
                        # A championship already entered per junior category (e.g. uci-2027-81391-mj).
                        # Its junior race days must stay inside the championship dates.
                        counts['calendarChampionshipsKnown'] = counts.get('calendarChampionshipsKnown', 0) + 1
                        if all(candidate['date'] <= race['date'] and race['enddate'] <= candidate['enddate'] for race in members):
                            championships_verified.add(candidate['sourceUrl'])
                        else:
                            review.append({'sourceUrl': candidate['sourceUrl'], 'raceId': members[0]['id'], 'category': 'date_conflict',
                                           'reason': f"UCI calendar now dates this championship {candidate['date']} to {candidate['enddate']}, "
                                                     'outside the stored junior race dates; existing dates retained',
                                           'evidence': [{'sourceUrl': candidate['sourceUrl'],
                                                         'fields': {'date': candidate['date'], 'enddate': candidate['enddate']}}]})
                        continue
                    if rid not in by_id and category != 'MJ' and women_race_known(candidate, by_id.values()):
                        # A national calendar added this women's race before the WJ calendar was read.
                        counts['calendarKnownFromNationalCalendar'] += 1
                        continue
                    if rid not in by_id:
                        counts['calendarNewCandidates2027'] += 1
                    try:
                        result = uci_responses.get(candidate['sourceUrl'])
                        if isinstance(result, Exception):
                            raise result
                        if result is None:
                            result = fetcher.get(candidate['sourceUrl'], {})
                            uci_responses[candidate['sourceUrl']] = result
                        if result.get('notModified'):
                            # Cached full UCI validation is required, not just date observations.
                            cached = previous.get('sources', {}).get(candidate['sourceUrl'], {}).get(detail_key)
                            if not cached or any(cached.get(k) != candidate.get(k) for k in ('name', 'date', 'enddate', 'countryCode')):
                                raise ValueError('UCI cached detail cannot verify changed calendar; manual review required')
                            detail = cached
                        else:
                            detail = None
                        if result.get('redirectedHost'):
                            raise ValueError('UCI competition detail redirected to a different resource')
                        if not result.get('notModified') and result.get('contentType') != 'text/html':
                            raise ValueError('UCI competition detail did not provide HTML')
                        if not result.get('notModified'):
                            detail = confirmed_uci_detail(result['body'].decode('utf-8', errors='replace'), candidate)
                        if not detail:
                            raise ValueError('UCI Men Junior calendar and competition detail do not agree on name, date, category or class')
                        if candidate['sourceUrl'] in state['sources']:
                            state['sources'][candidate['sourceUrl']][detail_key] = {**detail, 'name': candidate['name'], 'countryCode': candidate['countryCode']}
                        counts['calendarVerified2027'] += 1
                        if rid in by_id:
                            # Exact UCI competition ID resolves the edition even if its name
                            # changed; do not silently rewrite a whole event from a calendar.
                            race = by_id[rid]
                            if not in_season(race):
                                review.append({'sourceUrl': candidate['sourceUrl'], 'reason': 'Existing UCI ID belongs to a different year'})
                                continue
                            fields = {'date': detail['date'], 'enddate': detail['enddate']}
                            calendar_verified.append({'raceId': rid, 'fields': fields, 'sourceUrl': candidate['sourceUrl']})
                            if all(race.get(key) == value for key, value in fields.items()):
                                continue
                            already = [p for p in proposed if p['raceId'] == rid]
                            if already:
                                if any(p['fields'].get('date') != fields['date'] or p['fields'].get('enddate') != fields['enddate'] for p in already):
                                    review.append({'sourceUrl': candidate['sourceUrl'], 'reason': 'Contradictory UCI updates for one competition ID'})
                                continue
                            proposed.append({'raceId': rid, 'fields': fields, 'sourceUrl': candidate['sourceUrl'],
                                             'adapter': 'uci-competition-v1',
                                             'previousFields': {key: race.get(key) for key in fields}})
                            continue
                        linked = matching_2026_edition(candidate, races)
                        entry = edition_from_uci_calendar(candidate, detail, now, linked)
                        new_editions.append({'newEdition': entry, 'sourceUrl': candidate['sourceUrl'],
                                             'adapter': 'uci-calendar-and-detail-v1'})
                    except Exception as e:
                        review.append({'sourceUrl': candidate['sourceUrl'], 'reason': str(e)[:250],
                                       'raceId': rid})
            except Exception as e:
                counts['calendarChecked'] = False
                review.append({'sourceUrl': calendar_url, 'reason': str(e)[:250]})
        # The championship detail page has no per-category reader; the calendar check above verifies it.
        review[:] = [item for item in review if not (item.get('sourceUrl') in championships_verified
                                                     and item.get('category') == 'needs_reader_2027')]
        for url in championships_verified:
            rec = state['sources'].get(url)
            if rec and rec.get('lastCheckedAt') == now:
                rec.update(needsReview=False, reviewReasons=[], supportedRecords=max(1, rec.get('supportedRecords', 0)))

    # Whole national calendars: the records of this season that no stored link points to.
    national_unmatched, national_places, national_cancelled, national_listed = [], [], [], set()
    national_events = {}
    state['nationalCalendars'] = previous.get('nationalCalendars', {})
    if not fixtures and not args.limit:
        try:
            calendars, calendar_review = read_calendars(fetcher, previous=state['nationalCalendars'])
            class_caches = {}
            for name, result in calendars.items():
                junior_road = [e for e in result['entries'] if e['road'] and e['sexes']]
                if getattr(result['reader'], 'classes_from_detail', False):
                    # Event classes read on earlier runs (NCF), refreshed weekly.
                    class_caches[name] = fetch_details(fetcher, result['reader'], junior_road,
                                                       cache=state['nationalCalendars'].get(name, {}).get('classCache'),
                                                       today=dt.date.fromisoformat(now[:10]))
                else:
                    fetch_details(fetcher, result['reader'], junior_road)
            national = national_plan(calendars, list(by_id.values()), now, new_edition)
            national_events = event_sources(calendars)
        except Exception as e:  # a reader bug must not stop the daily scan
            review.append({'sourceUrl': 'https://www.youngpeloton.eu/', 'category': 'unsupported_or_changed',
                           'reason': 'National calendar stage failed: ' + str(e)[:200]})
        else:
            review.extend(calendar_review + national['review'])
            proposed.extend(national['proposed'])
            calendar_verified.extend(national['verified'])
            new_editions.extend(national['newEditions'])
            national_unmatched = national['unmatched']
            national_places = national['places']
            national_cancelled, national_listed = national['cancelled'], national['listed']
            counts['nationalCalendars'] = national['stats']
            previous_calendars = state['nationalCalendars']
            state['nationalCalendars'] = {}
            for name, result in calendars.items():
                junior = [e for e in result['entries'] if e['road'] and e['sexes'] and not e.get('cancelled')]
                pending = sorted({str(e['eventId']) for e in junior if e.get('pending')})
                listed = {str(e['eventId']) for e in junior if not e.get('pending')}
                # Entries awaiting federation approval (KNWU) that are now approved.
                approved = sorted(set(previous_calendars.get(name, {}).get('pendingEventIds', [])) & listed)
                counts['nationalCalendars'].setdefault(name, {})['approvedSinceLastRun'] = len(approved)
                # An empty read keeps the last count, so its warning stays until the calendar is read again.
                known_entries = previous_calendars.get(name, {}).get('entries', 0)
                state['nationalCalendars'][name] = {'lastCheckedAt': now, 'pages': result['pages'],
                                                    'entries': len(result['entries']) or known_entries, 'pageErrors': len(result['errors']),
                                                    'pendingEventIds': pending}
                if name in class_caches:
                    state['nationalCalendars'][name]['classCache'] = class_caches[name]

    verified = [
        {'raceId': observed.get('targetRaceId', rid), 'fields': observed['fields'], 'sourceUrl': url}
        for url, record in state['sources'].items()
        if record.get('status') == 'ok' and record.get('lastCheckedAt') == now and record.get('supportedRecords', 0)
        for rid, observed in record.get('observations', {}).items()
        if observed.get('targetRaceId', rid) in by_id and in_season(by_id[observed.get('targetRaceId', rid)])
    ]
    # A federation calendar and its detail are independent current observations.
    # Preserve the existing edition when those two official surfaces disagree.
    federation_dates = {}
    for parent, record in state['sources'].items():
        if record.get('status') == 'ok' and record.get('lastCheckedAt') == now:
            for child, pairs in record.get('calendarDateEvidence', {}).items():
                for pair in pairs:
                    federation_dates.setdefault(child, []).append((parent, pair))
    for item in list(new_editions):
        for parent, pair in federation_dates.get(item['sourceUrl'], []):
            new_editions.append({**item, 'sourceUrl': parent, 'newEdition': {**item['newEdition'], 'date': pair[0], 'enddate': pair[1]}})
    for item in proposed + verified:
        for parent, pair in federation_dates.get(item['sourceUrl'], []):
            calendar_verified.append({'raceId': item['raceId'], 'sourceUrl': parent,
                                      'fields': {'date': pair[0], 'enddate': pair[1]}})
    proposed, new_editions, conflicts = reconcile(proposed, new_editions, verified + calendar_verified)
    review.extend(conflicts)
    counts['dateConflicts'] = len(conflicts)

    existing_identities = {identity(r) for r in races if in_season(r)}
    added = 0
    added_ids = set()
    # Prefer official UCI competition IDs when both a federation page and
    # the UCI calendar identify the same edition.
    for item in sorted(new_editions, key=lambda x: (not x['newEdition']['id'].startswith(UCI_ID), x['newEdition']['id'])):
        race = item['newEdition']
        if identity(race) in existing_identities:
            continue
        # Ambiguous archive identities need review instead of merging distinct races.
        originals = {r['id'] for r in races if not in_season(r) and identity(r) == identity(race) and not r.get('duplicate') and r.get('state') != 'merged'}
        if len(originals) > 1 and not race['id'].startswith(UCI_ID) and not race.get('openRace'):
            review.append({'sourceUrl': item['sourceUrl'], 'reason': f'Ambiguous known race identity; {YEAR} edition not added'})
            continue
        confirmed[race['id']] = race
        existing_identities.add(identity(race))
        added += 1
        added_ids.add(race['id'])
        history['changes'].append({'at': now, 'raceId': race['id'], 'sourceUrl': item['sourceUrl'], 'adapter': item['adapter'], 'before': None, 'after': race})
    counts['confirmed2027Added'] = added
    # Races added by earlier runs under older name rules (type, non-competitive rides).
    counts['newRacesTidied'] = len(tidy_new_races(confirmed, now, history))
    counts['placesFilled'] = len(fill_places(confirmed, national_places, now, history))
    counts['emptyTextRepaired'] = len(repair_empty_text(confirmed))
    counts['linkedToEarlierEdition'] = len(link_editions(confirmed, by_id.values()))
    counts['locationsFilled'] = len(locate(confirmed, ffc_points(state['sources'])))

    # A source-wide template change should not rewrite many races at once.
    from collections import Counter
    adapter_counts = Counter(o['adapter'] for rec in state['sources'].values() for o in rec.get('observations', {}).values())
    changed_counts = Counter(p['adapter'] for p in proposed)
    blocked_adapters = {a for a,n in changed_counts.items() if n > 10 and n > adapter_counts[a] * .25}
    if blocked_adapters:
        review.append({'reason': 'Adapter mass-change circuit breaker', 'adapters': sorted(blocked_adapters)})
        kept = []
        for p in proposed:
            if p['adapter'] in blocked_adapters:
                pass  # Keep evidence; unchanged race data causes another comparison next run.
            else:
                kept.append(p)
        proposed = kept
    # Stop a broken reader or source redesign from silently rewriting the archive.
    if len(proposed) > max(25, int(len(by_id) * .02)):
        review.append({'reason': 'Mass-change circuit breaker', 'proposedUpdates': len(proposed)})
        proposed = []
    for change in proposed:
        rid = change['raceId']
        existing = overlay['races'].get(rid, {'fields': {}})
        before = {k: by_id[rid].get(k) for k in change['fields']}
        merged = {**existing['fields'], **change['fields']}
        # Place changes invalidate the old approximate map location.
        if 'place' in change['fields']:
            merged.update(lat=None, lon=None, precision='')
        overlay['races'][rid] = {'fields': merged, 'updatedAt': now, 'sourceUrl': change['sourceUrl'], 'adapter': change['adapter']}
        history['changes'].append({'at': now, 'raceId': rid, 'sourceUrl': change['sourceUrl'], 'adapter': change['adapter'], 'before': before, 'after': change['fields']})
    counts['existingDatesUpdated'] = len({p['raceId'] for p in proposed})
    cancelled_ids, reinstated_ids, cancellation_review = apply_cancellations(
        overlay, by_id, national_cancelled, national_listed, now, history)
    review.extend(cancellation_review)
    counts['cancelledByCalendar'], counts['reinstatedByCalendar'] = len(cancelled_ids), len(reinstated_ids)
    counts['updatedRaces'] = len({p['raceId'] for p in proposed} | set(cancelled_ids) | set(reinstated_ids)) + added
    # Persist consecutive blocked days per host. A parked host is one actionable
    # item, not thousands of daily deferrals.
    attempted_by_host = defaultdict(list)
    for url, rec in state['sources'].items():
        if rec.get('lastAttemptAt') == now:
            attempted_by_host[urlsplit(url).hostname].append(rec)
    # A host whose sources were all removed by the cleanup is no longer monitored.
    monitored_hosts = {urlsplit(u).hostname for u in registry}
    state['hostBlocks'] = {host: block for host, block in update_host_blocks(
        host_blocks, attempted_by_host, dict(fetcher.blocked), set(probes), today, now).items()
        if host in monitored_hosts}
    skipped_by_host = Counter(urlsplit(u).hostname for u, why in skipped.items() if why == 'parkedHost')
    counts['parkedHosts'] = {}
    for host in sorted(parked):
        block = state['hostBlocks'].get(host)
        if not block:
            continue  # Its probe succeeded this run; all sources return tomorrow.
        counts['parkedHosts'][host] = {k: block.get(k) for k in ('days', 'since', 'reason', 'lastProbeAt')} | {
            'skippedSources': skipped_by_host[host]}
        review.append({'sourceUrl': 'https://' + host + '/', 'category': 'host_parked',
                       'skippedSources': skipped_by_host[host],
                       'reason': f"Host parked after {block.get('days')} consecutive blocked days "
                                 f"({block.get('reason')}); {skipped_by_host[host]} sources not checked, "
                                 f"probed weekly. Consider removing these sources or requesting access."})
    # Review categories distinguish access failures, unsupported readers,
    # and genuine identity/date conflicts. Large source lists must be
    # understandable without downloading thousands of individual rows.
    from collections import Counter
    for item in review:
        item['category'] = review_category(item)
    # Sources failing on several consecutive checks are retried weekly and listed
    # once in persistentFailures instead of every day in the review list.
    # A stored link to a whole calendar that a national reader reads, or to an
    # event page that reader listed today, is not a reader gap.
    covered_review = []
    for item in review:
        reader_name = item['category'] in ('needs_reader_2027', 'pdf_2027_review') and national_reader_for(item.get('sourceUrl', ''), national_events)
        if reader_name:
            covered_review.append(item)
            rec = state['sources'].get(item['sourceUrl'])
            if rec and rec.get('lastCheckedAt') == now:
                rec.update(needsReview=False, reviewReasons=[], nationalCalendar=reader_name, nationalCalendarAt=now)
    review = [item for item in review if item not in covered_review]
    counts['coveredByNationalCalendar'] = len(covered_review)
    # An organiser page whose earlier races all already have a new edition from an
    # official calendar adds nothing a reader could verify: the edition is listed.
    races_2027 = [r for r in by_id.values() if in_season(r)] + list(confirmed.values())
    covered_by_edition = []
    for item in review:
        if item['category'] != 'needs_reader_2027':
            continue
        linked = sorted(rid for rid in registry.get(item['sourceUrl'], {}).get('races', ())
                        if str(by_id.get(rid, {}).get('date', '')).startswith(f'{YEAR - 1}-'))
        editions = [edition_2027(by_id[rid], races_2027) for rid in linked]
        if linked and all(editions):
            covered_by_edition.append(item)
            rec = state['sources'].get(item['sourceUrl'])
            if rec and rec.get('lastCheckedAt') == now:
                rec.update(needsReview=False, reviewReasons=[], coveredBy2027Editions=sorted({e['id'] for e in editions}))
    review = [item for item in review if item not in covered_by_edition]
    counts['coveredBy2027Edition'] = len(covered_by_edition)
    persistent, kept = [], []
    for item in review:
        url = item.get('sourceUrl', '')
        rec = state['sources'].get(url)
        if (rec and failing_weekly(rec) and not item.get('deferred')
                and not protected(url, registry.get(url, {}), rec, race_dates, state['discoveredSources'], seeds)):
            persistent.append({'sourceUrl': url, 'category': item['category'], 'reason': item.get('reason', ''),
                               'failingSince': rec.get('failingSince'), 'failedChecks': rec.get('failureDays'),
                               'removedAfterThisRun': url in gone_sources})
        else:
            kept.append(item)
    for url, why in skipped.items():
        if why == 'failingWeekly':
            rec = previous_sources.get(url, {})
            persistent.append({'sourceUrl': url, 'category': 'not_checked_today', 'reason': str(rec.get('error') or ''),
                               'failingSince': rec.get('failingSince'), 'failedChecks': rec.get('failureDays'),
                               'removedAfterThisRun': False})
    for item in kept:
        if item.get('category') == 'needs_reader_2027' and 'dates2027' in state['sources'].get(item['sourceUrl'], {}):
            item['dates2027'] = state['sources'][item['sourceUrl']]['dates2027']
    decisions = read_json(DECISIONS, [])
    baselines = {key: dates for key, dates in previous.get('decisionBaselines', {}).items()
                 if any(f"{d.get('category')} {d.get('sourceUrl')}" == key for d in decisions if isinstance(d, dict))}
    review, acknowledged = apply_decisions(kept, decisions, baselines)
    state['decisionBaselines'] = baselines
    counts['persistentFailures'] = sorted(persistent, key=lambda item: item['sourceUrl'])
    counts['failingWeeklySources'] = sum(why == 'failingWeekly' for why in skipped.values())
    counts['goneSources'] = len(gone_sources)
    counts['acknowledgedReview'] = acknowledged
    new_items, resolved = review_delta(review, previous_review)
    counts['newReviewItems'] = [{k: item[k] for k in ('sourceUrl', 'category', 'reason') if k in item} for item in new_items[:50]]
    counts['newReviewItemCount'] = len(new_items)
    counts['resolvedSinceLastRun'] = resolved
    category_counts = Counter()
    hosts = Counter()
    host_errors = Counter()
    for item in review:
        category = review_category(item)
        item['category'] = category
        host = urlsplit(item.get('sourceUrl', '')).hostname or 'unknown'
        item['host'] = host
        category_counts[category] += 1
        if not item.get('deferred'):
            hosts[host] += 1
        if category in ('blocked_403','rate_limited','not_found_404','timeout','too_large','other_network_error'):
            host_errors[host] += 1
    counts['reviewCategories'] = dict(sorted(category_counts.items()))
    counts['topReviewHosts'] = [{'host': h, 'count': n} for h,n in hosts.most_common(20)]
    counts['topErrorHosts'] = [{'host': h, 'count': n} for h,n in host_errors.most_common(15)]
    counts['needsReview'] = sum(not item.get('deferred', False) for item in review)
    counts['uniqueSourcesRequiringReview'] = len({item['sourceUrl'] for item in review
        if item.get('sourceUrl') and not item.get('deferred')})
    counts['recognized2027Sources'] = counts['supportedSources']
    counts['sourcesWith2027Evidence'] = sum(rec.get('status') == 'ok' and rec.get('lastCheckedAt') == now and
                                            bool(rec.get('targetYearEvidence') or rec.get('observations'))
                                            for rec in state['sources'].values())
    counts['newlyConfirmedRaceDates'] = added
    national_ids = {item['newEdition']['id'] for item in new_editions if item['adapter'].startswith('national-calendar-')}
    counts['nationalCalendarNewEditions'] = len(national_ids & added_ids)
    counts['nationalCalendarUnmatchedJunior'] = len(national_unmatched)
    counts['new2027RacesDiscovered'] = len({item['newEdition']['id'] for item in new_editions if not item['newEdition'].get('source2026Id')
                                          and item['newEdition']['id'] in added_ids})
    counts.update(host_summaries(review, registry, state['sources'], now))
    priority_review = sorted((item for item in review if not item.get('deferred')), key=lambda item: (
        item.get('category') not in ('date_conflict', 'identity_conflict', 'lost_2027_evidence'),
        not state['sources'].get(item.get('sourceUrl'), {}).get('targetYearEvidence', False),
        item.get('host') not in ('competitions.ffc.fr', 'www.federciclismo.it', 'cycling.vlaanderen', 'mijn.knwu.nl'),
        item.get('sourceUrl', '')))
    counts['importantUnresolvedSources'] = [{k: item[k] for k in ('sourceUrl', 'reason', 'category') if k in item}
                                           for item in priority_review[:20]]
    # Redirects read at their new location; the list lets a person update stored links in bulk.
    moved_sources = sorted(({'sourceUrl': url, 'movedTo': rec['movedTo']} for url, rec in state['sources'].items()
                            if rec.get('lastCheckedAt') == now and rec.get('status') == 'ok' and rec.get('movedTo')),
                           key=lambda item: item['sourceUrl'])
    counts['movedSources'] = len(moved_sources)
    counts['reportEntries'] = len(review)
    counts['httpRequests'] = fetcher.requests
    counts['retries'] = fetcher.retries
    counts['deferredHosts'] = dict(sorted(fetcher.blocked.items()))
    counts['durationSeconds'] = round(time.monotonic() - started, 2)
    counts.update(coverage(registry, state['sources'], by_id, now, skipped))
    state['hostCooldowns'] = {host: until for host, until in fetcher.cooldowns.items() if until > time.time()}
    finished = dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00', 'Z')
    # Keep history complete in the data branch (Git also preserves prior snapshots).
    status = {'schemaVersion': 1, 'lastRunAt': finished, 'startedAt': now, 'readerVersion': READER_VERSION, 'complete': counts['attempted'] + len(skipped) == len(registry), 'mode': 'fixture' if fixtures else 'live', **counts, 'invalidSourceCount': len(invalid), 'review': review, 'movedSourcesList': moved_sources,'supportedAdapters': [f'UCI {YEAR} competition details', 'FFC event records', 'FCI event records', 'Schema.org Event with exact name and season', 'National calendars: ' + ', '.join(reader.name for reader in NATIONAL_READERS)], 'targetYear': YEAR, 'updateScope': f'verified {YEAR} dates of known or uniquely identified new UCI/FFC U19 road races, {YEAR} editions of known U19 road races listed in national federation calendars, and new U19 road races those calendars list with a junior class', 'note': f'All monitored source URLs are accounted for: checked, waiting for their weekly recheck (no {YEAR} information found), or on a parked host. Result lists, documents, timing and social media pages and past-season event records are not monitored; {YEAR} editions are read from national federation calendars instead. Transient failures receive bounded retries; repeated access denials defer the remaining host sources without bypassing restrictions, and hosts blocked for several consecutive days are parked and probed weekly. Explicit same-site {YEAR} links are checked with the same identity and date rules. Conflicting dates are retained for review. 2026 archives are preserved.'}
    overlay['updatedAt'] = now
    report = {**status, 'nationalCalendarUnmatched': national_unmatched[:400], 'sourceCleanupSamples': cleanup['samples']}
    for name, data in [('state', state), ('overrides', overlay), ('history', history), ('status', {k:v for k,v in status.items() if k != 'review'}), ('report', report)]:
        (out / (name + '.json')).write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n')
    print(json.dumps(status | {'review': len(review)}, ensure_ascii=False), flush=True)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as f:
            from notify import build_digest
            digest, _ = build_digest(report, history)
            f.write('## Daily source check\n\n' + digest + '\n' +
                    '\n'.join(f'- {k}: {v}' for k, v in counts.items() if not isinstance(v, (list, dict))) +
                    '\n\nUnsupported or failed sources preserve existing race data. Full details: report.json artifact.\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default='sync-data')
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument('--workers', type=int, default=12)
    parser.add_argument('--fixtures')
    parser.add_argument('--full', action='store_true',
                        help='Check every registered source, ignoring the weekly rotation and parked hosts')
    run(parser.parse_args())
