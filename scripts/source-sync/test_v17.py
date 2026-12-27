"""V17: Polish (PZKol) and Austrian (Cycling Austria) calendars; combined M/Ž races; form POSTs."""
import pinned_season  # noqa: F401  (first: sets the season)
import datetime as dt
import unittest
import urllib.request
from email.message import Message

import national_calendars as nc
from confirmations import edition
from test_national_calendars import race
from transport import Fetcher as RealFetcher

NOW = '2026-12-20T00:00:00Z'
PL_PAGE = 'https://www.pzkol.pl/kalendarz/szosa'
MEN, WOMEN = nc.PZKol().seeds()


def pl_row(eid, dates, name, rank='INNE', title='Inne Wyścigi', place='Sobótka'):
    link = f'https://www.pzkol.pl/kalendarz/{eid},some-race-{eid}.html'
    return (f'<tr><td><a href="{link}">{dates}</a></td><td><a href="{link}">{name}</a></td>'
            f'<td><a href="{link}" title="Polski Związek Kolarski">{place}</a></td>'
            f'<td><a href="{link}" data-toggle="tooltip" title="{title}">{rank}</a></td>'
            f'<td><a href="{link}">POL</a></td><td></td><td></td></tr>')


def pl_table(*rows):
    return ('<table class="table"><thead><tr><th>Data</th><th>Nazwa</th></tr></thead><tbody>'
            + ''.join(rows) + '</tbody></table>')


def at_item(eid, date, when, name, disciplines='Stra&szlig;enrennen', state='genehmigt', region='Tirol', page=''):
    suffix = f'&amp;filter=page={page}' if page else ''
    return (f'<div data-disziplin="{disciplines}" data-date="{date}" class="uk-margin-remove-top filter {region} '
            f'Stra&szlig;e stra&szlig;enrennen"><a href="/index.php?option=com_events&amp;view=event&amp;id={eid}{suffix}" '
            f'class="om_card"><div class="uk-heading-small uk-text-uppercase">{when}&nbsp;|</div>'
            f'<div class="oerv-date-plus-dot"><span class="color-dot dot-list {state}"></span></div>'
            f'<h3 class="el-title">{name}</h3></a></div>')


def at_event(eid, summary=None, races=(), place='6306 Söll'):
    lines = ['Kalender', 'Ernst Feuchtner Gedenkrennen', 'Start/Ziel', place, 'Datum', 'So, 4. April 2027',
             'Sparte', 'Straße', 'Disziplin', 'Straßenrennen']
    if summary:
        lines += ['Kategorien', summary]
    lines.append('Zurück zur Übersicht')
    for i, categories in enumerate(races, 1):
        lines += [f'Rennen {i}', 'ÖRV CUP', categories, 'Disziplin', 'Straßenrennen', 'Distanz', '86.4 km']
    body = ''.join(f'<div>{line}</div>' for line in lines)
    return f'<html><head></head><body><main><a href="?id={eid}">x</a>{body}</main></body></html>'


AT_ID = 'F872352324254E258A8DA248C0487432'
AT_ENTRY = {'eventId': AT_ID, 'enddate': '2027-04-04'}


class Poland(unittest.TestCase):
    def test_rows_dates_ranks_and_cancellations(self):
        body = pl_table(pl_row(3001, '29.03.2027', 'XIV Memoriał Eryka Stolarza, V Memoriał Krzysztofa Sadowskiego'),
                        pl_row(3002, '17-18.04.2027', 'ZAWODY ODWOŁANE - Memoriał Kowalczyka'),
                        pl_row(3003, '30.04-3.05.2027', 'Course de Cujavie-Poméranie UCI 2.1', 'UCI', 'Wyścigi UCI'),
                        pl_row(3004, '20-27.09.2027', 'Mistrzostwa Świata', 'MS', 'Mistrzostwa Świata i Europy'),
                        pl_row(3005, '03.10.2027', 'Mistrzostwa Polski w kolarstwie gravelowym', 'MP'),
                        pl_row(2999, '12.10.2026', 'Old season'),
                        pl_row(3006, '31.02.2027', 'Not a date'))
        entries, more = nc.PZKol().parse(body, WOMEN)
        self.assertEqual(more, [])
        got = {e['eventId']: e for e in entries}
        self.assertEqual(sorted(got), ['3001', '3002', '3003', '3004', '3005'])
        self.assertEqual(got['3001']['sexes'], {'U19W'})
        self.assertEqual((got['3001']['date'], got['3001']['enddate'], got['3001']['category']),
                         ('2027-03-29', '2027-03-29', 'Inne Wyścigi'))
        self.assertEqual((got['3002']['date'], got['3002']['enddate'], got['3002']['cancelled']), ('2027-04-17', '2027-04-18', True))
        self.assertEqual((got['3003']['date'], got['3003']['enddate'], got['3003']['uci']), ('2027-04-30', '2027-05-03', True))
        self.assertFalse(got['3004']['road'])  # a championship abroad
        self.assertFalse(got['3005']['road'])  # gravel
        self.assertEqual(got['3001']['sourceUrl'], 'https://www.pzkol.pl/kalendarz/3001,some-race-3001.html')
        self.assertEqual(got['3001']['calendarUrl'], PL_PAGE)

    def test_empty_answer_is_a_season_without_events_and_a_page_is_a_layout_change(self):
        self.assertEqual(nc.PZKol().parse('  \n', MEN), ([], []))
        with self.assertRaises(ValueError):
            nc.PZKol().parse('<html>error</html>', MEN)

    def test_both_categories_make_one_entry(self):
        reader = nc.PZKol()
        men, _ = reader.parse(pl_table(pl_row(3001, '29.03.2027', 'Memoriał')), MEN)
        women, _ = reader.parse(pl_table(pl_row(3001, '29.03.2027', 'Memoriał'), pl_row(3002, '04.04.2027', 'Kobiety')), WOMEN)
        merged = {e['eventId']: e['sexes'] for e in reader.finalize(men + women)}
        self.assertEqual(merged, {'3001': {'U19M', 'U19W'}, '3002': {'U19W'}})

    def test_the_form_is_sent_with_the_pages_token_and_cookie(self):
        class Fetcher:
            def __init__(self):
                self.calls = []

            def get(self, url, previous, headers=None, data=None):
                self.calls.append((url, headers, data))
                if data is None:
                    return {'body': b'<meta name="csrf-token" content="tok123">', 'redirectedHost': False,
                            'setCookie': ['XSRF-TOKEN=abc; path=/', 'pzkol_session=xyz; path=/; httponly']}
                return {'body': pl_table(pl_row(3001, '29.03.2027', 'Memoriał')).encode(), 'redirectedHost': False}
        fetcher, reader = Fetcher(), nc.PZKol()
        results, review = nc.read_calendars(fetcher, [reader])
        self.assertEqual(review, [])
        self.assertEqual(results['PZKol']['entries'][0]['sexes'], {'U19M', 'U19W'})
        self.assertEqual([c[0] for c in fetcher.calls], [PL_PAGE, PL_PAGE + '?v=l', PL_PAGE + '?v=l'])  # one token for both
        _, headers, data = fetcher.calls[1]
        self.assertEqual(headers['X-CSRF-TOKEN'], 'tok123')
        self.assertEqual(headers['Cookie'], 'XSRF-TOKEN=abc; pzkol_session=xyz')
        self.assertIn(b'ctg%5B%5D=7', data)
        self.assertIn(b'season=2027', data)
        self.assertIn(b'ctg%5B%5D=8', fetcher.calls[2][2])

    def test_new_polish_race_uses_the_federation_event_number(self):
        reader = nc.PZKol()
        entries = reader.finalize(reader.parse(pl_table(pl_row(3010, '06.06.2027', 'Wyścig o Puchar Wójta Gminy Nowej')), MEN)[0])
        out = nc.plan({reader.name: {'reader': reader, 'entries': entries, 'pages': 2, 'errors': []}}, [], NOW, edition)
        new = out['newEditions'][0]['newEdition']
        self.assertEqual((new['officialEventId'], new['sex'], new['country']), ('PL-PZK-3010', 'U19M', 'Poljska'))


class Austria(unittest.TestCase):
    def test_list_items_dates_state_and_next_page(self):
        reader = nc.CyclingAustria()
        items = [at_item(AT_ID, '2027-04-04', 'So, 4. April 2027', '39. Ernst Feuchtner Gedenkrennen', state='antrag', page=2),
                 at_item('A' * 32, '2027-05-27', 'Do, 27. Mai 2027&ndash;So, 30. Mai 2027', 'Oberösterreich Rundfahrt',
                         'Etappenrennen', region='Ober&ouml;sterreich'),
                 at_item('B' * 32, '2027-06-06', 'So, 6. Juni 2027', 'Glocknerkönig', 'Cycling 4 All'),
                 at_item('C' * 32, '2027-03-02', 'Mo, 1. März 2027', 'Wrong date'),
                 at_item('D' * 32, '2026-12-27', 'So, 27. Dezember 2026', 'Old season')]
        url = 'https://cyclingaustria.at/index.php/kalender?view=events&page=2'
        entries, more = reader.parse(''.join(items), url)
        got = {e['eventId']: e for e in entries}
        self.assertEqual(sorted(got), sorted([AT_ID, 'A' * 32, 'B' * 32]))
        self.assertTrue(got[AT_ID]['pending'])
        self.assertEqual(got[AT_ID]['sourceUrl'], f'https://cyclingaustria.at/index.php?option=com_events&view=event&id={AT_ID}')
        self.assertEqual((got['A' * 32]['date'], got['A' * 32]['enddate'], got['A' * 32]['region']),
                         ('2027-05-27', '2027-05-30', 'Oberösterreich'))
        self.assertFalse(got['A' * 32]['pending'])
        self.assertFalse(got['B' * 32]['road'])  # a mass ride
        self.assertEqual(more, [])
        _, more = reader.parse(''.join(items[:1] * 20), url)
        self.assertEqual(more, ['https://cyclingaustria.at/index.php/kalender?view=events&page=3'])
        # The address without index.php was gone on 26 December 2026; a stored link to it is still this calendar.
        self.assertEqual(reader.seeds(), ['https://cyclingaustria.at/index.php/kalender?view=events&page=1'])
        for page in ('https://cyclingaustria.at/kalender', 'https://www.cyclingaustria.at/index.php/kalender/', *more):
            self.assertTrue(reader.covers(page), page)
        self.assertFalse(reader.covers('https://cyclingaustria.at/index.php/news'))

    def test_categories_and_fields_from_the_event_page(self):
        reader = nc.CyclingAustria()
        summary = reader.parse_detail(at_event(AT_ID, 'AMATEURE HERREN, MEN JUNIORS, U17 männlich, WOMEN JUNIORS'), AT_ENTRY)
        self.assertEqual((summary['sexes'], summary['fields'], summary['place']), ({'U19M', 'U19W'}, {}, 'Söll'))
        self.assertEqual(summary['classes'], ['MEN JUNIORS', 'WOMEN JUNIORS'])
        races = reader.parse_detail(at_event(AT_ID, None, ['MEN ELITE, MEN U23', 'WOMEN ELITE, WOMEN JUNIORS, WOMEN U23',
                                                           'AMATEURE HERREN, MEN JUNIORS', 'MEN JUNIORS',
                                                           'U17 weiblich, WOMEN JUNIORS']), AT_ENTRY)
        self.assertEqual(races['fields'], {'U19M': 'junior', 'U19W': 'youth'})
        open_only = reader.parse_detail(at_event(AT_ID, None, ['AMATEURE HERREN, MEN JUNIORS']), AT_ENTRY)
        self.assertEqual(open_only['fields'], {'U19M': 'open'})
        self.assertEqual(reader.parse_detail(at_event(AT_ID, 'U17 männlich, MEN ELITE'), AT_ENTRY)['sexes'], set())
        self.assertIsNone(reader.parse_detail(at_event('0' * 32, 'MEN JUNIORS'), AT_ENTRY))

    def test_requested_dates_are_not_read_or_used(self):
        reader = nc.CyclingAustria()
        approved = {'eventId': AT_ID, 'road': True, 'pending': False, 'sexes': {'U19M', 'U19W'}, 'category': 'Straßenrennen',
                    'sourceUrl': 'https://cyclingaustria.at/e1', 'enddate': '2027-04-04', 'place': ''}
        requested = {**approved, 'eventId': 'E' * 32, 'pending': True, 'sourceUrl': 'https://cyclingaustria.at/e2'}

        class Fetcher:
            calls = []

            def get(self, url, previous):
                self.calls.append(url)
                return {'body': at_event(AT_ID, None, ['MEN JUNIORS']).encode(), 'redirectedHost': False}
        cache = nc.fetch_details(Fetcher(), reader, [approved, requested], cache={}, today=dt.date(2026, 12, 20))
        self.assertEqual(Fetcher.calls, ['https://cyclingaustria.at/e1'])
        self.assertEqual(approved['sexes'], {'U19M'})
        self.assertEqual((approved['fields'], approved['place']), ({'U19M': 'junior'}, 'Söll'))
        self.assertEqual(requested['sexes'], {'U19M', 'U19W'})  # counted as not yet approved
        self.assertEqual(cache[AT_ID]['fields'], {'U19M': 'junior'})

    def test_new_austrian_races_follow_the_race_list(self):
        reader = nc.CyclingAustria()
        def entry(eid, name, fields, sexes=('U19M',)):
            return {'eventId': eid, 'name': name, 'date': '2027-06-13', 'enddate': '2027-06-13', 'discipline': '',
                    'category': 'Straßenrennen', 'sexes': set(sexes), 'fields': fields, 'uci': False, 'road': True,
                    'cancelled': False, 'pending': False, 'place': 'Linz', 'region': '',
                    'sourceUrl': f'https://cyclingaustria.at/{eid}', 'calendarUrl': 'https://cyclingaustria.at/kalender?view=events'}
        entries = [entry('1', 'Juniorenrennen Linz', {'U19M': 'junior'}), entry('2', 'Nachwuchsrennen Steyr', {'U19M': 'youth'}),
                   entry('3', 'Preis von Wels', {'U19M': 'open'}), entry('4', 'Rennen ohne Ausschreibung', {})]
        out = nc.plan({reader.name: {'reader': reader, 'entries': entries, 'pages': 1, 'errors': []}}, [], NOW, edition)
        added = {a['newEdition']['name']: a['newEdition'].get('openRace', 0) for a in out['newEditions']}
        self.assertEqual(added, {'Juniorenrennen Linz': 0, 'Nachwuchsrennen Steyr': 2, 'Preis von Wels': 1})
        self.assertEqual([u['name'] for u in out['unmatched']], ['Rennen ohne Ausschreibung'])
        self.assertTrue(out['newEditions'][0]['newEdition']['officialEventId'].startswith('AT-CA-'))


class CombinedRaces(unittest.TestCase):
    def entry(self, sexes, eid='9', date='2027-04-04'):
        return {'eventId': eid, 'name': '39. Ernst Feuchtner Gedenkrennen in Söll', 'date': date, 'enddate': date,
                'discipline': '', 'category': '', 'sexes': set(sexes), 'uci': False, 'road': True, 'cancelled': False,
                'place': '', 'region': '', 'sourceUrl': f'https://cyclingaustria.at/{eid}',
                'calendarUrl': 'https://cyclingaustria.at/kalender?view=events'}

    def plan(self, entries, races):
        reader = nc.CyclingAustria()
        return nc.plan({reader.name: {'reader': reader, 'entries': entries, 'pages': 1, 'errors': []}}, races, NOW, edition)

    def test_one_edition_of_a_combined_race(self):
        known = race('AT-AT-005', '38. Ernst Feuchtner Gedenkrennen in Söll', '2026-04-19', country='AT', sex='M/Ž')
        out = self.plan([self.entry({'U19M', 'U19W'})], [known])
        self.assertEqual([(a['newEdition']['sex'], a['newEdition']['source2026Id']) for a in out['newEditions']],
                         [('M/Ž', 'AT-AT-005')])
        men_only = self.plan([self.entry({'U19M'})], [known])
        self.assertEqual([a['newEdition']['sex'] for a in men_only['newEditions']], ['M'])

    def test_a_combined_2027_race_gets_one_piece_of_evidence(self):
        known = race('AT-AT-005', 'Ernst Feuchtner Gedenkrennen in Söll', '2026-04-19', country='AT', sex='M/Ž')
        current = edition(known, {'date': '2027-04-03', 'enddate': '2027-04-03'}, 'https://x', NOW)
        out = self.plan([self.entry({'U19M', 'U19W'})], [known, current])
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(len(out['verified']), 1)
        self.assertEqual(len(out['proposed']), 1)

    def test_edition_2027_finds_a_combined_edition(self):
        known = race('AT-AT-005', 'Ernst Feuchtner Gedenkrennen in Söll', '2026-04-19', country='AT', sex='M/Ž')
        other = {**race('x', 'Ernst Feuchtner Gedenkrennen in Söll', '2027-04-18', country='AT', sex='Ž')}
        self.assertEqual(nc.edition_2027(known, [other])['id'], 'x')


class Names(unittest.TestCase):
    def test_edition_numbers_inside_a_name(self):
        key = nc.calendar_key
        self.assertEqual(key('XIII Memoriał Eryka Stolarza, IV Memoriał Krzysztofa'),
                         key('XIV Memoriał Eryka Stolarza, V Memoriał Krzysztofa'))
        self.assertEqual(key('65. Radsaisoneröffnungsrennen Leonding'), key('66. Radsaisoneröffnungsrennen Leonding'))
        self.assertEqual(key('64.Int. Raiffeisen Kirschblütenrennen Wels'), key('65.Int. Raiffeisen Kirschblütenrennen Wels'))
        self.assertNotEqual(key('BOA Nachwuchscup Rennen II'), key('BOA Nachwuchscup Rennen IV'))  # series rounds
        self.assertIn('1 2', key('GP Vorarlberg UCI 1.2'))
        self.assertNotEqual(key('Youth Tour 1. etape'), key('Youth Tour 2. etape'))  # stages
        self.assertNotEqual(key('Filter Temposari 3. etapp'), key('Filter Temposari 4. etapp'))
        self.assertEqual(key('VII CHALLENGE LA SUBBETICA - VI TROFEO PRIEGO'), key('VIII CHALLENGE LA SUBBETICA - VII TROFEO PRIEGO'))
        self.assertIn('cc rafa', key('CRONOESCALADA - CC RAFA VALLS'))
        self.assertIn('uno x', key('Uno-X Norgescup'))


class FormPost(unittest.TestCase):
    def test_post_sends_the_form_and_returns_cookies(self):
        sent = []

        class Response:
            status = 200

            def __init__(self):
                self.headers = Message()
                self.headers['Content-Type'] = 'text/html'
                self.headers['Set-Cookie'] = 'a=1; path=/'
                self.headers['Set-Cookie'] = 'b=2'

            def read(self, _):
                return b'<table></table>'

            def close(self):
                pass
        fetcher = RealFetcher()
        fetcher.safe = lambda url: None
        fetcher.opener.open = lambda request, timeout: (sent.append(request), Response())[1]
        result = fetcher.get('https://www.pzkol.pl/kalendarz/szosa?v=l', {'etag': 'x', 'lastModified': 'y'},
                             headers={'X-CSRF-TOKEN': 't'}, data=b'season=2027')
        request = sent[0]
        self.assertIsInstance(request, urllib.request.Request)
        self.assertEqual((request.get_method(), request.data), ('POST', b'season=2027'))
        self.assertIsNone(request.get_header('If-none-match'))
        self.assertIsNone(request.get_header('If-modified-since'))
        self.assertEqual(request.get_header('Content-type'), 'application/x-www-form-urlencoded; charset=UTF-8')
        self.assertEqual(result['setCookie'], ['a=1; path=/', 'b=2'])


if __name__ == '__main__':
    unittest.main()
