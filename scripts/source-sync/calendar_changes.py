"""Published races that their national calendar cancels, reinstates or no longer lists.

The website shows a cancelled race with a badge and alerts people who saved it,
so only the calendar's own word under the race's own number counts:

- cancelled in the calendar: marked cancelled, unless another calendar still
  lists the race or it is a UCI race; those are for a person;
- listed again: the mark is removed;
- not listed any more at all: nothing changes, a person is told.
"""
from collections import defaultdict
from urllib.parse import urlsplit

MAX_CANCELLED_PER_READER = 10
MAX_MISSING_PER_CALENDAR = 5
MARK = {'state': 'cancelled'}


def missing_races(results, races, listed, today, event_number):
    """Review items for coming races whose calendar, read completely, lists them under no number or name.

    `races` are this season's published races, `listed` the IDs matched to a calendar
    entry today and `event_number(reader, number)` the official ID of a calendar entry.
    """
    numbers, complete, incomplete_hosts = set(), {}, set()
    for result in results.values():
        reader = result['reader']
        numbers.update(event_number(reader, entry['eventId']) for entry in result['entries'])
        if result['entries'] and not result['errors']:
            complete.setdefault(event_number(reader, ''), reader)
        else:
            incomplete_hosts.add(reader.host)
    missing = defaultdict(list)
    published = defaultdict(int)
    for race in races:
        official = str(race.get('officialEventId') or '')
        prefix = next((p for p in complete if official.startswith(p)), None)
        if (not prefix or race['date'] < today or race.get('state') == 'cancelled'
                or urlsplit(race.get('sourceUrl') or '').hostname in incomplete_hosts):
            continue
        published[prefix] += 1
        if official not in numbers and race['id'] not in listed:
            missing[prefix].append(race)
    review = []
    for prefix, found in sorted(missing.items()):
        reader = complete[prefix]
        if len(found) > max(MAX_MISSING_PER_CALENDAR, published[prefix] // 4):
            review.append({'sourceUrl': reader.seeds()[0], 'category': 'unsupported_or_changed',
                           'reason': f'{reader.name} calendar no longer lists {len(found)} of {published[prefix]} published races; '
                                     'its event numbers or layout may have changed'})
            continue
        review.extend({'sourceUrl': race['sourceUrl'], 'raceId': race['id'], 'category': 'maybe_cancelled',
                       'reason': f'{reader.name} calendar no longer lists {race["name"]} ({race["date"]}); check whether it is cancelled'}
                      for race in sorted(found, key=lambda r: (r['date'], r['id'])))
    return review


def apply_cancellations(overlay, by_id, cancelled, listed, now, history):
    """Mark or unmark cancelled races in the overlay. Returns (marked IDs, unmarked IDs, review items)."""
    marked, unmarked, review = [], [], []
    by_adapter = defaultdict(dict)
    for item in cancelled:
        race = by_id.get(item['raceId'])
        if race and race.get('state') != 'cancelled':
            by_adapter[item['adapter']].setdefault(item['raceId'], item)
    for adapter, items in sorted(by_adapter.items()):
        if len(items) > MAX_CANCELLED_PER_READER:
            review.append({'sourceUrl': next(iter(items.values()))['sourceUrl'], 'category': 'safety_circuit_breaker',
                           'reason': f'{adapter} marks {len(items)} published races as cancelled at once; none changed'})
            continue
        for rid, item in sorted(items.items()):
            if rid in marked:
                continue
            if rid in listed or rid.startswith('uci-'):
                review.append({'sourceUrl': item['sourceUrl'], 'raceId': rid, 'category': 'maybe_cancelled',
                               'reason': f'A national calendar cancels {by_id[rid]["name"]} ({by_id[rid]["date"]}), '
                                         + ('the UCI calendar decides' if rid.startswith('uci-') else 'another one still lists it')})
                continue
            existing = overlay['races'].get(rid, {'fields': {}})
            overlay['races'][rid] = {'fields': {**existing['fields'], **MARK}, 'updatedAt': now,
                                     'sourceUrl': item['sourceUrl'], 'adapter': adapter}
            history['changes'].append({'at': now, 'raceId': rid, 'sourceUrl': item['sourceUrl'], 'adapter': adapter,
                                       'before': {'state': by_id[rid].get('state')}, 'after': dict(MARK)})
            marked.append(rid)
    still = {item['raceId'] for item in cancelled}
    for rid in sorted(set(listed) - still):
        record = overlay['races'].get(rid)
        # Only a mark that a calendar set: an organiser's own cancellation stays.
        if not record or record['fields'].get('state') != 'cancelled' or not record.get('adapter', '').startswith('national-calendar-'):
            continue
        fields = {k: v for k, v in record['fields'].items() if k != 'state'}
        if fields:
            overlay['races'][rid] = {**record, 'fields': fields, 'updatedAt': now}
        else:
            del overlay['races'][rid]
        history['changes'].append({'at': now, 'raceId': rid, 'sourceUrl': record['sourceUrl'], 'adapter': record['adapter'],
                                   'before': dict(MARK), 'after': {'state': 'active'}})
        unmarked.append(rid)
    return marked, unmarked, review
