"""National calendar readers and source cleanup (layouts checked 2026-12-06)."""
import pinned_season  # noqa: F401  (first: sets the season)
import json
import unittest

import national_calendars as nc
from confirmations import edition
from relevance import irrelevant_reason, prune

NOW = '2026-12-06T00:00:00Z'
FCI_URL = 'https://www.federciclismo.it/ricerca-gare/?site=strada_it&mese=03&anno2=2027'


def fci_row(rid, day, month, name, cls, discipline='Strada'):
    return (f'<a class="wp-race-info fci-race-result" href="/ricerca-gare/dettaglio-gara/?raceid={rid}&amp;site=strada_it&amp;mese=03&amp;anno2=2027">'
            f'<div class="wp-race-date"><span class="fci-race-day">{day}</span><span class="fci-race-month">{month}</span>'
            f'<span class="fci-race-year">2027</span></div><div class="fci-race-main"><span class="wp-race-class" '
            f'style="background-color:#968875">{discipline}</span><div class="wp-race-details">{name}</div>'
            f'<div class="wp-race-id-class"><span>ID Gara: {rid}</span><span>Classe: {cls}</span></div></div>'
            f'<div class="wp-race-location"><strong>TOSCANA</strong><span>LOC. CERBAIA</span></div></a>')


FCI_PAGE = ('<div class="fci-race-summary" role="status"><strong>26 gare</strong><span>Risultati 1–15 · Pagina 1 di 2</span></div>'
            + fci_row(183420, '07', 'Marzo', 'G.P. GIULIANO BARONTI', '(1.14) Juniores ')
            + fci_row(183423, '25', 'Marzo', 'TROFEO MICHELE SCARPONI', '(2.14) Juniores a tappe ')
            + fci_row(183247, '14', 'Marzo', '14° PICCOLO TROFEO ALFREDO BINDA - VALLI DEL VERBANO', '(1,1 WJ) Donne Juniores ')
            + fci_row(183290, '06', 'Marzo', 'STRADE BIANCHE', '(1.UWT) un giorno World Tour'))
FCI_DETAIL = ('<div>Strada</div><h1>TROFEO MICHELE SCARPONI</h1><p>ID Gara: 183423 | Data: 25/03/2027 - 27/03/2027</p>'
              '<p>Localita:</p><p>CAMERINO</p><p>Approvazione:</p><p>In fase di approvazione</p><h3>ORGANIZZATORE</h3>')

RFEC_URL = 'https://rfec.com/index.php/es/smartweb/seccion/calendario/rfec/2027/0/0/0'


def rfec_row(pid, dates, discipline, kind, name, categories, link=False):
    more = (f'<a data-ajax="false" target="_blank" href="https://rfec.com/index.php/smartweb/inscripciones/prueba/{pid}-X">MÁS</a>'
            if link else '<img src="estrella-gris.png" onclick="logueate();"/>')
    cell = f'<td data-toggle="modal" data-target="#prueba{pid}" class="td-calendario">'
    return (f'<tr style="background-color:">{cell}<div style="display:none;">1801609200</div>'
            f'<a role="button" href="#collapse{pid}">{dates}</a></td>{cell}{discipline}</td>{cell}{categories[:20]}...</td>'
            f'{cell}{kind}</td>{cell}{name}</td>{cell}VALENCIA (ALICANTE)</td>{cell}CLUB</td>'
            f'<td class="td-calendario-sin-cursor">{more}</td><td class="oculto">JUNIOR</td></tr>'
            f'<div class="modal fade" id="prueba{pid}" tabindex="-1"><p><b>{name}</b></p>'
            f'<p><span style="color:#e32c22"><b>TIPO: </b></span>{kind}</p>'
            f'<p><span style="color:#e32c22"><b>CATEGORÍAS: </b></span> {categories} </p></div>')


RFEC_PAGE = ('<table>' + rfec_row(35336, '14 MAY<br>16 MAY', 'Carretera', '2.14.1', 'IV VUELTA CICLISTA A LOS VALLES CANTABROS', 'Junior', True)
             + rfec_row(35833, '10<br>ABR', 'Carretera', '1.14.5', 'XII TROFEO SANTIAGO SANTANA', 'Elite fem., Junior, Junior fem., Sub-23 Fem.')
             + rfec_row(35888, '03<br>ENE', 'CicloCross', '1.33.5', 'VII URDIAINGO ZIKLO-KROSSA', 'Cadete, Junior, Junior fem.')
             + rfec_row(36001, '10<br>ABR', 'Carretera', '1.1 MJ', "TROFEU 15 D'ABRIL", 'Junior') + '</table>')

CV_URL = nc.CyclingVlaanderen().seeds()[0]
CV_BODY = json.dumps({'data': {'races': [
    {'id': 15344, 'date': '2027-03-29', 'description_2': 'RETIE (A)', 'description': 'Juniores 1.14 NAT', 'category': '1.14',
     'status': 'active', 'is_request': False},
    {'id': 15328, 'date': '2027-07-21', 'description_2': 'DEINZE (O)', 'description': '1.16J Meisjes Juniores', 'category': '1.16J',
     'status': 'active', 'is_request': False},
    {'id': 15213, 'date': '2027-01-01', 'description_2': 'BAAL (VB)', 'description': 'Veldrijden Juniors UCI', 'category': 'VELDJ',
     'status': 'active', 'is_request': False},
    {'id': 11300, 'date': '2027-04-04', 'description_2': 'OUDENAARDE (O)', 'description': 'UCI', 'category': 'MJ1.1',
     'status': '', 'is_request': True},
]}})


def race(rid, name, date, country='IT', sex='M', **extra):
    return {'id': rid, 'name': name, 'date': date, 'enddate': extra.pop('enddate', date), 'countryCode': country,
            'country': country, 'sex': sex, 'type': 'Road race', 'place': 'X', 'confirmation': 'U19 confirmed',
            'status': '', 'sourceUrl': 'https://example.org/' + rid, 'proofUrl': '', 'resultUrl': '', 'bucket': 'confirmed',
            'state': 'active', 'duplicate': 0, 'lat': None, 'lon': None, 'precision': '', 'region': '',
            'roadUnconfirmed': 0, **extra}


class Fetcher:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, previous):
        self.calls.append(url)
        if url not in self.pages:
            raise ValueError('HTTP Error 404: Not Found')
        return {'body': self.pages[url].encode(), 'contentType': 'text/html', 'redirectedHost': False}


class CalendarKey(unittest.TestCase):
    def test_edition_numbers_years_and_junior_labels_are_ignored(self):
        self.assertEqual(nc.calendar_key('59° COPPA BELRICETTO'), nc.calendar_key('60° COPPA BELRICETTO'))
        self.assertEqual(nc.calendar_key('XLIII CHALLENGE X'), nc.calendar_key('XLIV CHALLENGE X'))
        self.assertEqual(nc.calendar_key('LII GRAN PREMIO MONTEMAYOR - 2027'), nc.calendar_key('LI GRAN PREMIO MONTEMAYOR'))
        self.assertEqual(nc.calendar_key('46A CURSA DEL LLOBREGAT'), 'cursa del llobregat')
        self.assertEqual(nc.calendar_key('Kuurne - Brussel - Kuurne Juniors'), nc.calendar_key('KUURNE-BRUSSEL-KUURNE (W)'))
        self.assertEqual(nc.calendar_key('29°  TROFEO COMUNE DI VERTOVA - 24°  MEM. PIETRO'), 'trofeo comune di vertova mem pietro')

    def test_stage_day_numbers_stay_distinct(self):
        self.assertNotEqual(nc.calendar_key('CIRCUITO CANTABRO DIA 1'), nc.calendar_key('CIRCUITO CANTABRO DIA 2'))

    def test_a_name_that_is_only_a_number_is_kept(self):
        self.assertEqual(nc.calendar_key('1000'), '1000')


class Readers(unittest.TestCase):
    def test_fci_rows_classes_and_pagination(self):
        entries, more = nc.FCI().parse(FCI_PAGE, FCI_URL)
        by_id = {e['eventId']: e for e in entries}
        self.assertEqual(set(by_id), {'183420', '183423', '183247', '183290'})
        self.assertEqual((by_id['183420']['date'], by_id['183420']['enddate']), ('2027-03-07', '2027-03-07'))
        self.assertEqual(by_id['183420']['sexes'], {'U19M'})
        self.assertFalse(by_id['183420']['uci'])
        self.assertIsNone(by_id['183423']['enddate'])  # stage race: the list only has the start
        self.assertEqual((by_id['183247']['sexes'], by_id['183247']['uci']), ({'U19W'}, True))
        self.assertEqual(by_id['183290']['sexes'], set())
        self.assertTrue(by_id['183420']['sourceUrl'].startswith('https://www.federciclismo.it/ricerca-gare/dettaglio-gara/?raceid=183420'))
        self.assertEqual(more, [FCI_URL + '&pagina=2'])
        self.assertEqual(nc.FCI().parse(FCI_PAGE, FCI_URL + '&pagina=2')[1], [])

    def test_fci_detail_range_and_cancellation(self):
        entry = {'eventId': '183423', 'date': '2027-03-25'}
        self.assertEqual(nc.FCI().parse_detail(FCI_DETAIL, entry),
                         {'date': '2027-03-25', 'enddate': '2027-03-27', 'cancelled': False})
        cancelled = FCI_DETAIL.replace('In fase di approvazione', 'Annullata')
        self.assertTrue(nc.FCI().parse_detail(cancelled, entry)['cancelled'])
        self.assertIsNone(nc.FCI().parse_detail(FCI_DETAIL, {'eventId': '183423', 'date': '2027-03-26'}))
        self.assertIsNone(nc.FCI().parse_detail(FCI_DETAIL, {'eventId': '999', 'date': '2027-03-25'}))

    def test_rfec_rows(self):
        entries, more = nc.RFEC().parse(RFEC_PAGE, RFEC_URL)
        by_id = {e['eventId']: e for e in entries}
        self.assertEqual(more, [])
        valles = by_id['35336']
        self.assertEqual((valles['date'], valles['enddate'], valles['sexes'], valles['road']),
                         ('2027-05-14', '2027-05-16', {'U19M'}, True))
        self.assertTrue(valles['sourceUrl'].startswith('https://rfec.com/index.php/smartweb/inscripciones/prueba/35336-'))
        santana = by_id['35833']
        self.assertEqual((santana['sexes'], santana['sourceUrl']), ({'U19M', 'U19W'}, RFEC_URL))
        self.assertFalse(by_id['35888']['road'])
        self.assertTrue(by_id['36001']['uci'])

    def test_cycling_vlaanderen_skips_requests_and_other_disciplines(self):
        entries, _ = nc.CyclingVlaanderen().parse(CV_BODY, CV_URL)
        by_id = {e['eventId']: e for e in entries}
        self.assertEqual(set(by_id), {'15344', '15328', '15213'})
        self.assertEqual(by_id['15344']['sexes'], {'U19M'})
        self.assertEqual(by_id['15328']['sexes'], {'U19W'})
        self.assertFalse(by_id['15213']['road'])
        self.assertEqual(nc.CyclingVlaanderen().parse('not json', CV_URL), ([], []))


class Fetching(unittest.TestCase):
    def test_pages_details_and_failures(self):
        fetcher = Fetcher({FCI_URL: FCI_PAGE,
                           'https://www.federciclismo.it/ricerca-gare/dettaglio-gara/?raceid=183423&site=strada_it&mese=03&anno2=2027': FCI_DETAIL})
        reader = nc.FCI()
        reader.seeds = lambda: [FCI_URL]
        results, review = nc.read_calendars(fetcher, [reader])
        self.assertEqual(results['FCI']['pages'], 1)
        self.assertEqual(results['FCI']['errors'], [FCI_URL + '&pagina=2'])
        self.assertEqual(len(review), 1)
        self.assertIn('calendar page unavailable', review[0]['reason'])
        entries = results['FCI']['entries']
        self.assertEqual(nc.fetch_details(fetcher, reader, entries), 1)
        self.assertEqual(next(e for e in entries if e['eventId'] == '183423')['enddate'], '2027-03-27')

    def test_an_empty_calendar_after_a_full_one_is_reported(self):
        reader = nc.FCI()
        reader.seeds = lambda: [FCI_URL]
        _, review = nc.read_calendars(Fetcher({FCI_URL: '<html></html>'}), [reader], {'FCI': {'entries': 120}})
        self.assertEqual(review[0]['category'], 'unsupported_or_changed')
        _, review = nc.read_calendars(Fetcher({FCI_URL: '<html></html>'}), [reader], {'FCI': {'entries': 3}})
        self.assertEqual(review, [])


def run_plan(entries, races, reader=None):
    reader = reader or nc.FCI()
    return nc.plan({reader.name: {'reader': reader, 'entries': entries, 'pages': 1, 'errors': []}}, races, NOW, edition)


def entry(name, date, enddate=None, sexes=('U19M',), uci=False, eid='1'):
    return {'eventId': eid, 'name': name, 'date': date, 'enddate': enddate or date, 'road': True, 'sexes': set(sexes),
            'uci': uci, 'category': '(1.14) Juniores', 'sourceUrl': f'https://www.federciclismo.it/x?raceid={eid}',
            'calendarUrl': FCI_URL}


class Matching(unittest.TestCase):
    def test_known_2026_race_gets_a_2027_edition(self):
        out = run_plan([entry('60° COPPA BELRICETTO', '2027-02-28')], [race('IT-1', '59° COPPA BELRICETTO', '2026-03-01')])
        self.assertEqual(len(out['newEditions']), 1)
        new = out['newEditions'][0]['newEdition']
        self.assertTrue(new['id'].startswith('confirmed-2027-'))
        self.assertEqual((new['date'], new['enddate'], new['name'], new['source2026Id'], new['officialEventId']),
                         ('2027-02-28', '2027-02-28', '60° COPPA BELRICETTO', 'IT-1', 'IT-FCI-1'))
        self.assertEqual((new['bucket'], new['state'], new['duplicate']), ('confirmed', 'active', 0))
        self.assertEqual(out['stats']['FCI']['newEditions'], 1)

    def test_sex_must_match_the_junior_category(self):
        out = run_plan([entry('COPPA X', '2027-03-01', sexes=('U19W',))], [race('IT-1', 'COPPA X', '2026-03-01')])
        self.assertEqual(out['newEditions'], [])
        self.assertTrue(out['unmatched'][0]['reason'].startswith('junior road race not in Young Peloton'))

    def test_far_from_the_anniversary_is_not_the_same_event(self):
        out = run_plan([entry('STADEN', '2027-08-28')], [race('BE-1', 'STADEN', '2026-02-28')])
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(out['stats']['FCI']['outsideDateWindow'], 1)

    def test_two_known_races_are_a_review_item(self):
        out = run_plan([entry('COPPA X', '2027-03-01')], [race('IT-1', 'COPPA X', '2026-03-01'), race('IT-2', '5° COPPA X', '2026-03-08')])
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(out['review'][0]['category'], 'identity_conflict')

    def test_days_of_one_event_listed_separately_make_one_edition(self):
        # FCI lists both days of a two-day women's junior race under separate IDs, in 2026 and 2027.
        known = [race('IT-1', '5° GIRO X DONNE JUNIORES', '2026-09-08', sex='Ž'), race('IT-2', '5° GIRO X DONNE JUNIORES', '2026-09-09', sex='Ž')]
        days = [entry('6° GIRO X DONNE JUNIORES', '2027-09-07', sexes=('U19W',), eid='1'),
                entry('6° GIRO X DONNE JUNIORES', '2027-09-08', sexes=('U19W',), eid='2')]
        out = run_plan(days, known)
        self.assertEqual(out['review'], [])
        self.assertEqual(len(out['newEditions']), 1)
        added = out['newEditions'][0]['newEdition']
        self.assertEqual((added['date'], added['enddate'], added['source2026Id']), ('2027-09-07', '2027-09-08', 'IT-1'))

    def test_daily_entries_of_a_stored_stage_race_are_not_a_date_conflict(self):
        stored = race('confirmed-2027-' + 'b' * 20, 'VUELTA X JUNIOR', '2027-02-13', sex='U19M', enddate='2027-02-14')
        days = [entry('VUELTA X JUNIOR', '2027-02-13', eid='1'), entry('VUELTA X JUNIOR', '2027-02-14', eid='2')]
        out = run_plan(days, [stored])
        self.assertEqual(out['proposed'], [])
        self.assertEqual([v['fields'] for v in out['verified']], [{'date': '2027-02-13', 'enddate': '2027-02-14'}])

    def test_existing_edition_is_verified_and_a_national_date_change_proposed(self):
        races = [race('IT-1', 'COPPA X', '2026-03-01'), race('confirmed-2027-' + 'a' * 20, 'COPPA X', '2027-03-07', sex='M')]
        out = run_plan([entry('COPPA X', '2027-03-14')], races)
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(out['verified'][0]['raceId'], 'confirmed-2027-' + 'a' * 20)
        self.assertEqual(out['proposed'][0]['fields'], {'date': '2027-03-14', 'enddate': '2027-03-14'})

    def test_uci_editions_are_only_verified(self):
        races = [race('uci-2027-1', 'Gran Premio del Perdono', '2027-03-29', sex='U19M')]
        out = run_plan([entry('GRAN PREMIO DEL PERDONO', '2027-03-30', uci=True)], races)
        self.assertEqual(out['proposed'], [])
        self.assertEqual(out['verified'][0]['fields']['date'], '2027-03-30')

    def test_linked_2027_edition_is_found_by_source_id(self):
        races = [race('IT-1', 'COPPA X', '2026-03-01'), race('confirmed-2027-' + 'b' * 20, 'Coppa X Juniores Renamed', '2027-02-28', source2026Id='IT-1')]
        out = run_plan([entry('COPPA X', '2027-02-28')], races)
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(out['stats']['FCI']['matchedExisting2027'], 1)

    def test_uci_class_and_missing_end_date_add_nothing(self):
        races = [race('IT-1', 'COPPA X', '2026-03-01'), race('IT-2', 'GIRO Y', '2026-05-01')]
        stage = entry('GIRO Y', '2027-04-30')
        stage['enddate'] = None
        out = run_plan([entry('COPPA X', '2027-02-28', uci=True), stage], races)
        self.assertEqual(out['newEditions'], [])
        self.assertEqual((out['stats']['FCI']['leftToUciCalendar'], out['stats']['FCI']['missingEndDate']), (1, 1))

    def test_start_only_disagreement_is_review(self):
        races = [race('uci-2027-5', 'GIRO Y', '2027-05-01', enddate='2027-05-03', sex='U19M')]
        stage = entry('GIRO Y', '2027-04-30')
        stage['enddate'] = None
        out = run_plan([stage], races)
        self.assertEqual(out['review'][0]['category'], 'date_conflict')

    def test_possible_duplicate_of_another_2027_race_is_review(self):
        races = [race('IT-1', 'TROFEO BUFFONI', '2026-09-13'), race('uci-2027-9', 'Trofeo Buffoni Juniores Montignoso', '2027-09-12', sex='U19M')]
        out = run_plan([entry('58° TROFEO BUFFONI MONTIGNOSO', '2027-09-12')], races)
        self.assertEqual(out['newEditions'], [])

    def test_circuit_breaker(self):
        races = [race(f'IT-{i}', f'COPPA {i:04d} ALFA', '2026-03-01') for i in range(160)]
        entries = [entry(f'COPPA {i:04d} ALFA', '2027-02-28', eid=str(i)) for i in range(160)]
        out = run_plan(entries, races)
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(out['review'][-1]['category'], 'safety_circuit_breaker')


def knwu_race(rid, event, date, status='Approved', discipline='Wegwielrennen', categories=(('U19 (2e jaars Junior)', 'Male'),),
              event_name='68e Ronde van Pijnacker', name='Klasse 1/Junioren (M)', classification='Nationale wedstrijd'):
    return {'id': rid, 'eventId': event, 'date': date + 'T14:00:00', 'status': status, 'disciplineName': discipline,
            'eventName': event_name, 'name': name, 'classificationName': classification,
            'raceCategories': [{'categoryName': n, 'categoryGender': g} for n, g in categories]}


class KnwuCalendar(unittest.TestCase):
    def setUp(self):
        self.reader = nc.KNWU()
        self.url = self.reader.seeds()[0]

    def body(self, items, total=None):
        return json.dumps({'totalCount': len(items) if total is None else total, 'items': items})

    def test_seed_asks_for_junior_road_races_newest_first(self):
        self.assertIn('sorting=date+desc', self.url)
        self.assertIn('raceDisciplineIds%5B0%5D.value=1', self.url)
        self.assertIn('raceCategoryIds%5B7%5D.value=182', self.url)
        self.assertEqual(self.reader.headers['X-FederationID'], nc.KNWU.FEDERATION)

    def test_pagination_stops_below_the_season(self):
        items = [knwu_race(i, 1, '2027-05-01') for i in range(100)]
        _, more = self.reader.parse(self.body(items, 400), self.url)
        self.assertEqual(more, [self.reader.page_url(100)])
        items[-1] = knwu_race(99, 1, '2026-12-30')
        _, more = self.reader.parse(self.body(items, 400), self.url)
        self.assertEqual(more, [])
        self.assertEqual(self.reader.parse('oops', self.url), ([], []))

    def test_events_are_grouped_per_sex_and_only_approved_races_count(self):
        items = [knwu_race(1, 30, '2027-08-21'),
                 knwu_race(2, 30, '2027-08-21', categories=(('U18 (1e jaars Junior)', 'Female'), ('Elite', 'Female')),
                           name='Junioren, Nieuwelingen (V)'),
                 knwu_race(3, 31, '2027-06-01', status='Pending'),
                 knwu_race(4, 32, '2027-06-02', discipline='Veldrijden'),
                 knwu_race(5, 33, '2027-07-01', categories=(('Elite', 'Male'),)),
                 knwu_race(6, 34, '2027-05-01', classification='UCI Class 1'),
                 knwu_race(7, 35, '2027-05-14', name='Etappe 1'), knwu_race(8, 35, '2027-05-16', name='Etappe 3')]
        entries, _ = self.reader.parse(self.body(items), self.url)
        by_id = {e['eventId']: e for e in self.reader.finalize(entries)}
        self.assertEqual(by_id['30-U19M']['name'], '68e Ronde van Pijnacker — Klasse 1/Junioren (M)')
        self.assertEqual(by_id['30-U19W']['sexes'], {'U19W'})
        self.assertTrue(by_id['31-U19M']['pending'])
        self.assertFalse(by_id['32-U19M']['road'])
        self.assertEqual(by_id['33-none']['sexes'], set())
        self.assertTrue(by_id['34-U19M']['uci'])
        self.assertEqual((by_id['35-U19M']['date'], by_id['35-U19M']['enddate'], by_id['35-U19M']['name']),
                         ('2027-05-14', '2027-05-16', '68e Ronde van Pijnacker'))
        self.assertEqual(by_id['30-U19M']['sourceUrl'], 'https://mijn.knwu.nl/calendar/events/30')

    def test_matching_uses_the_event_part_of_the_name(self):
        races = [race('NL-KNWU-98111-M', '67e Ronde van Pijnacker — Klasse 1 (M)', '2026-08-22', country='NL'),
                 race('NL-KNWU-98112-M', '67e Ronde van Pijnacker — Junioren (M)', '2026-08-22', country='NL'),
                 race('NL-KNWU-98113-Ž', '67e Ronde van Pijnacker — Dames', '2026-08-22', country='NL', sex='Ž')]
        entries, _ = self.reader.parse(self.body([knwu_race(1, 30, '2027-08-21'), knwu_race(2, 30, '2027-08-21', status='Pending',
                                                  categories=(('U19 (2e jaars Junior)', 'Female'),))]), self.url)
        out = run_plan(self.reader.finalize(entries), races, self.reader)
        self.assertEqual(len(out['newEditions']), 1)  # two classes of one event on one day are one event
        new = out['newEditions'][0]['newEdition']
        self.assertEqual((new['source2026Id'], new['officialEventId'], new['date']),
                         ('NL-KNWU-98111-M', 'NL-KNWU-30-U19M', '2027-08-21'))
        self.assertEqual(out['stats']['KNWU']['notYetApproved'], 1)

    def test_headers_reach_the_fetcher(self):
        seen = {}

        class HeaderFetcher(Fetcher):
            def get(self, url, previous, headers=None):
                seen[url] = headers
                return super().get(url, previous)

        fetcher = HeaderFetcher({self.url: self.body([knwu_race(1, 30, '2027-08-21')])})
        results, review = nc.read_calendars(fetcher, [self.reader])
        self.assertEqual(seen[self.url]['X-FederationID'], nc.KNWU.FEDERATION)
        self.assertEqual((len(results['KNWU']['entries']), review), (1, []))


class Cleanup(unittest.TestCase):
    def test_reasons(self):
        cases = {
            'https://competitions.ffc.fr/resultats/resultat/2026/C4329088097/poullan/': 'results_page',
            'https://competitions.ffc.fr/calendrier/competition/2026/4329088097/poullan/': 'past_season_record',
            'https://www.uci.org/competition-details/2026/ROA/70001': 'past_season_record',
            'https://mijn.knwu.nl/calendar/races/114444': 'past_season_record',
            'https://www.federciclismo.it/ricerca-gare/dettaglio-gara/?raceid=181823&site=strada_it': 'past_season_record',
            'https://www.italiaciclismo.net/gara_juniores_35577_2026_05_10_samatzai.htm': 'past_season_record',
            'https://rfec.com/index.php/smartweb/inscripciones/prueba/32269-III-VUELTA': 'past_season_record',
            'https://cycling.vlaanderen/actions/cycling-api-module/api?method=races.json&from_date=2026-08-01&to_date=2026-08-31': 'past_season_record',
            'https://www.belgiancycling.be/app/uploads/results/2026/2026260-I.pdf': 'document',
            'https://live.eqtiming.com/api/Event/82803': 'timing_results',
            'https://www.facebook.com/events/1160448082872420': 'social_media',
            'https://t.me/s/vitebsk_sport/21824': 'social_media',
            'https://drive.google.com/file/d/abc/view': 'file_sharing',
            'https://www.ciclisme.cat/calendari/carretera?field_event_date_value%5Bvalue%5D%5Bdate%5D=01%2F01%2F2026&x=31%2F12%2F2026': 'past_season_calendar',
            'https://www.cyclingtimetrials.org.uk/svc/event-finder?interval=2026-01-01%2F2027-01-01&_size=100': 'past_season_calendar',
        }
        for url, reason in cases.items():
            self.assertEqual(irrelevant_reason(url), reason, url)
        for url in ('https://www.granfondoriccione.com/', 'https://www.uci.org/competition-details/2027/ROA/80554',
                    'https://competitions.ffc.fr/calendrier/competition/2027/4169005001/les-3-cols/',
                    'https://velo.ffc.fr/courses/la-sportbreizh-u19/', 'https://www.fpciclismo.pt/calendario',
                    CV_URL, RFEC_URL, FCI_URL):
            self.assertIsNone(irrelevant_reason(url), url)

    def test_protection_wins(self):
        registry = {
            'https://a.example/results/2026': {'races': {'r27'}},
            'https://b.example/results/2026': {'races': {'r26'}},
            'https://c.example/doc.pdf': {'races': {'r26'}},
            'https://d.example/results/x': {'races': set()},
            'https://e.example/uitslagen/2027-preview': {'races': set()},
            'https://f.example/results/old': {'races': set()},
        }
        previous = {'https://c.example/doc.pdf': {'pdfEvidence': {'has2027': True}},
                    'https://f.example/results/old': {'had2027Evidence': True}}
        result = prune(registry, previous, {'r27': '2027-05-01', 'r26': '2026-05-01'},
                       discovered={'https://d.example/results/x': {}})
        self.assertEqual(set(registry), {'https://a.example/results/2026', 'https://c.example/doc.pdf',
                                         'https://d.example/results/x', 'https://e.example/uitslagen/2027-preview',
                                         'https://f.example/results/old'})
        self.assertEqual(result['droppedSources'], 1)
        self.assertEqual(result['byReason'], {'results_page': 1})


class RenumberedSeriesStages(unittest.TestCase):
    def test_the_anniversary_picks_between_two_2026_races_of_one_name(self):
        a = race('ES-RFEC-33346-M', 'XL VOLTA LA MARINA 2026 - ETAPA 5', '2026-03-01', country='ES', sex='M')
        b = race('ES-RFEC-34579-M', 'XL VOLTA LA MARINA 2026 - ETAPA 5', '2026-03-15', country='ES', sex='M')
        out = run_plan([rfec_entry('XLI VOLTA LA MARINA 2027 - ETAPA 5', '2027-03-14')], [a, b], nc.RFEC())
        self.assertEqual([e['newEdition']['source2026Id'] for e in out['newEditions']], ['ES-RFEC-34579-M'])
        # Halfway between both: still a question for a person, with the entry shown.
        out = run_plan([rfec_entry('XLI VOLTA LA MARINA 2027 - ETAPA 5', '2027-03-07')], [a, b], nc.RFEC())
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(out['review'][0]['entry']['date'], '2027-03-07')


class SameEventNumber(unittest.TestCase):
    def test_a_renamed_entry_with_the_published_event_number_is_that_race(self):
        published = race('confirmed-2027-546cc4ab84a762fdd058', 'GP Filona', '2027-07-03', country='ES', sex='U19W',
                         officialEventId='ES-RFEC-9597')
        renamed = rfec_entry('Swiss Road Series - GP Filona', '2027-07-03', category='1.15 · Junior Fem.', sexes=('U19W',), eid='9597')
        out = run_plan([renamed], [published], nc.RFEC())
        self.assertEqual((out['newEditions'], out['review'], out['stats']['RFEC']['matchedExisting2027']), ([], [], 1))
        # Another number, another category or, under another name, another week is not the same race.
        for other in ({**renamed, 'eventId': '9598'}, {**renamed, 'sexes': {'U19M'}}, {**renamed, 'date': '2027-07-17', 'enddate': '2027-07-17'}):
            self.assertIsNone(nc.same_event_id(nc.RFEC(), other, next(iter(other['sexes'])), [{**published, 'name': 'Tour of Something'}]))

    def test_championship_words_do_not_make_two_races_twins(self):
        sabadell = race('confirmed-2027-7be89922be3025704ed2', '3º CAMPIONAT DE SABADELL FEMENI', '2027-03-06', country='ES', sex='Ž')
        toro = rfec_entry('XLIV CARRERA DEL TORO (CAMPIONAT DE MENORCA DE MUNTANYA)', '2027-03-06', category='3.4 · Elite fem., Junior fem.',
                          sexes=('U19W',), eid='35372')
        out = run_plan([toro], [sabadell], nc.RFEC())
        self.assertEqual(len(out['newEditions']), 1)
        self.assertEqual(out['review'], [])


class Edition2027(unittest.TestCase):
    def test_finds_the_listed_2027_edition_of_a_2026_race(self):
        old = race('BE-CV-13343', 'DANILITH NOKERE KOERSE (O)', '2026-03-14', country='BE', sex='M')
        uci = {'id': 'uci-2027-80530', 'name': 'Danilith Nokere Koerse MJ', 'date': '2027-03-13', 'enddate': '2027-03-13',
               'countryCode': 'BE', 'sex': 'U19M', 'duplicate': 0}
        self.assertEqual(nc.edition_2027(old, [uci])['id'], 'uci-2027-80530')
        self.assertIsNone(nc.edition_2027(old, [{**uci, 'sex': 'U19W'}]))
        self.assertIsNone(nc.edition_2027(old, [{**uci, 'date': '2027-06-13', 'enddate': '2027-06-13'}]))
        self.assertIsNone(nc.edition_2027(old, [{**uci, 'name': 'Omloop van het Houtland'}]))
        linked = {**uci, 'name': 'Something else', 'source2026Id': 'BE-CV-13343'}
        self.assertEqual(nc.edition_2027(old, [linked])['id'], 'uci-2027-80530')
        self.assertIsNone(nc.edition_2027({**old, 'date': '2027-03-14'}, [uci]))


class TidyNewRaces(unittest.TestCase):
    def test_types_and_non_competitive_rides_are_corrected(self):
        base = {'countryCode': 'ES', 'sex': 'U19M', 'state': 'active', 'sourceUrl': 'https://fccv.es/x'}
        confirmed = {
            'a': {**base, 'id': 'a', 'name': 'CAMPEONATO CYL CRI', 'date': '2027-04-11', 'enddate': '2027-04-11',
                  'type': 'Road race', 'status': 'New open race: x', 'openRace': 1},
            'b': {**base, 'id': 'b', 'name': 'X PRUEBA CARRETERA BUSCASTELL', 'date': '2027-03-14', 'enddate': '2027-03-14',
                  'type': 'Stage race', 'status': 'New open race: x', 'openRace': 1},
            'c': {**base, 'id': 'c', 'name': 'MARCHA DE LA RIBERA', 'date': '2027-09-12', 'enddate': '2027-09-12',
                  'type': 'Road race', 'status': 'New open race: x', 'openRace': 1},
            'd': {**base, 'id': 'd', 'name': 'VUELTA JUNIOR', 'date': '2027-05-01', 'enddate': '2027-05-03',
                  'type': 'Stage race', 'status': 'New race: x'},
            'f': {**base, 'id': 'f', 'name': 'CHALLENGE PLA DE MALLORCA 2027 - ETAPA 3', 'date': '2027-05-29', 'enddate': '2027-05-29',
                  'type': 'Stage race', 'status': 'New open race: x', 'openRace': 1},
            'e': {**base, 'id': 'e', 'name': 'MARCHA JUNIOR', 'date': '2027-05-01', 'enddate': '2027-05-01',
                  'type': 'Road race', 'status': '2027 dates published in the official national federation calendar.'},
        }
        history = {'changes': []}
        changed = nc.tidy_new_races(confirmed, NOW, history)
        self.assertEqual(sorted(changed), ['a', 'b', 'c'])
        self.assertEqual((confirmed['a']['type'], confirmed['b']['type'], confirmed['d']['type'], confirmed['f']['type']),
                         ('Time trial', 'Road race', 'Stage race', 'Stage race'))
        self.assertNotIn('c', confirmed)
        self.assertIn('e', confirmed)  # a continued 2026 race is not touched
        self.assertEqual(len(history['changes']), 3)
        self.assertEqual(nc.tidy_new_races(confirmed, NOW, history), [])

    def test_one_day_entries_are_not_stage_races_and_rides_are_not_added(self):
        reader = nc.RFEC()
        out = run_plan([rfec_entry('X PRUEBA CARRETERA', '2027-03-14', category='2 · Elite, Junior'),
                        rfec_entry('MARCHA CICLISTA DE LA RIBERA', '2027-09-12', category='1 · Elite, Junior', eid='2')], [], reader)
        self.assertEqual([a['newEdition']['type'] for a in out['newEditions']], ['Road race'])


if __name__ == '__main__':
    unittest.main()


class FCIDetailReader(unittest.TestCase):
    """The event-page reader must recognize editions the national calendar added."""
    URL = 'https://www.federciclismo.it/ricerca-gare/dettaglio-gara/?raceid=183423&site=strada_it&mese=03&anno2=2027'

    def read(self, race, body=FCI_DETAIL):
        from core import Page, read_fci
        return read_fci(Page(body), race, self.URL)

    def test_calendar_edition_is_read_by_official_event_id(self):
        race = {'id': 'confirmed-2027-abc', 'officialEventId': 'IT-FCI-183423', 'date': '2027-03-25', 'enddate': '2027-03-27'}
        fields = self.read(race)['fields']
        self.assertEqual((fields['date'], fields['enddate'], fields['place']), ('2027-03-25', '2027-03-27', 'CAMERINO'))
        self.assertNotIn('state', fields)
        cancelled = self.read(race, FCI_DETAIL.replace('In fase di approvazione', 'Annullata'))
        self.assertEqual(cancelled['fields']['state'], 'cancelled')

    def test_other_identities_and_reversed_ranges_are_ignored(self):
        for official in ('IT-FCI-183424', 'ES-RFEC-183423', None):
            self.assertIsNone(self.read({'id': 'confirmed-2027-abc', 'officialEventId': official, 'date': '2027-03-25', 'enddate': '2027-03-27'}))
        reversed_range = FCI_DETAIL.replace('25/03/2027 - 27/03/2027', '27/03/2027 - 25/03/2027')
        fields = self.read({'id': 'IT-183423', 'date': '2027-03-25', 'enddate': '2027-03-27'}, reversed_range)['fields']
        self.assertNotIn('date', fields)

    def test_single_date_never_collapses_a_multi_day_race(self):
        single = FCI_DETAIL.replace('25/03/2027 - 27/03/2027', '25/03/2027')
        fields = self.read({'id': 'IT-183423', 'date': '2027-03-25', 'enddate': '2027-03-27'}, single)['fields']
        self.assertNotIn('date', fields)
        fields = self.read({'id': 'IT-183423', 'date': '2027-03-25', 'enddate': '2027-03-25'}, single)['fields']
        self.assertEqual((fields['date'], fields['enddate']), ('2027-03-25', '2027-03-25'))


def rfec_entry(name, date, category='1.14.5 · Junior', sexes=('U19M',), eid='1', enddate=None, place='ESTEPA', uci=False):
    return {'eventId': eid, 'name': name, 'date': date, 'enddate': enddate or date, 'road': True, 'sexes': set(sexes),
            'uci': uci, 'category': category, 'place': place, 'region': 'SEVILLA',
            'sourceUrl': RFEC_URL, 'calendarUrl': RFEC_URL}


class NewRaces(unittest.TestCase):
    """Junior road races Young Peloton does not know become new 2027 races."""

    def test_unknown_junior_race_is_added_with_place_and_type(self):
        out = run_plan([rfec_entry('X MEMORIAL GUMER', '2027-03-13', place='MADRID', eid='35500')], [], nc.RFEC())
        self.assertEqual(len(out['newEditions']), 1)
        new = out['newEditions'][0]['newEdition']
        self.assertRegex(new['id'], r'^confirmed-2027-[a-f0-9]{20}$')
        self.assertEqual((new['name'], new['date'], new['enddate'], new['place'], new['region'], new['countryCode'], new['sex']),
                         ('X MEMORIAL GUMER', '2027-03-13', '2027-03-13', 'MADRID', 'SEVILLA', 'ES', 'U19M'))
        self.assertEqual((new['type'], new['source2026Id'], new['officialEventId'], new['bucket'], new['state']),
                         ('Road race', '', 'ES-RFEC-35500', 'confirmed', 'active'))
        self.assertEqual(out['stats']['RFEC']['newRaces'], 1)
        self.assertEqual(out['stats']['RFEC']['newEditions'], 0)
        self.assertEqual(out['unmatched'], [])

    def test_numbered_days_become_one_stage_race(self):
        days = [rfec_entry('VUELTA CICLISTA A SEVILLA - CHALLENGE GP LHOIST ESTEPA DIA 1', '2027-03-13', eid='1'),
                rfec_entry('VUELTA CICLISTA A SEVILLA - CHALLENGE GP LHOIST ESTEPA DIA 2', '2027-03-14', eid='2')]
        out = run_plan(days, [], nc.RFEC())
        self.assertEqual(len(out['newEditions']), 1)
        new = out['newEditions'][0]['newEdition']
        self.assertEqual((new['name'], new['date'], new['enddate'], new['type']),
                         ('VUELTA CICLISTA A SEVILLA - CHALLENGE GP LHOIST ESTEPA', '2027-03-13', '2027-03-14', 'Stage race'))
        # The next scan finds the race it added and adds nothing.
        again = run_plan(days, [new], nc.RFEC())
        self.assertEqual(again['newEditions'], [])
        self.assertEqual(again['review'], [])

    def test_a_race_added_once_is_matched_on_the_next_scan(self):
        item = rfec_entry('X MEMORIAL GUMER', '2027-03-13')
        new = run_plan([item], [], nc.RFEC())['newEditions'][0]['newEdition']
        again = run_plan([item], [new], nc.RFEC())
        self.assertEqual(again['newEditions'], [])
        self.assertEqual(again['stats']['RFEC']['matchedExisting2027'], 1)

    def test_younger_master_and_school_events_are_not_added(self):
        cases = [rfec_entry('CAMPEONATO DE ESPAÑA ESCOLAR', '2027-07-04', category='CEDE · Alevin, Cadete, Junior'),
                 rfec_entry('TROFEO CADETES', '2027-05-01'),
                 rfec_entry('COPA MASTER JUNIOR', '2027-05-08', category='1.25.5 · Elite, Junior, Master 30')]
        for case in cases:
            out = run_plan([case], [], nc.RFEC())
            self.assertEqual(out['newEditions'], [], case['name'])
            self.assertEqual(len(out['unmatched']), 1)

    def test_juniors_with_adult_categories_become_a_labelled_open_race(self):
        case = rfec_entry('XXXVII TROFEO SOCIAL INTERCLUB (1º DIA)', '2027-01-16', category='1.25.5 · Elite, Junior, Master 30')
        out = run_plan([case], [], nc.RFEC())
        new = out['newEditions'][0]['newEdition']
        self.assertEqual((new['openRace'], new['bucket'], new['sex']), (1, 'confirmed', 'U19M'))
        self.assertIn('every licensed rider can enter', new['status'])
        # A U19-only class stays an ordinary race.
        junior = run_plan([rfec_entry('TROFEO JUNIOR', '2027-05-01', category='1.14 · Junior')], [], nc.RFEC())
        self.assertNotIn('openRace', junior['newEditions'][0]['newEdition'])
        # A known 2026 race listed with adult categories keeps its link and gets the label.
        old = race('ES-RFEC-9', 'XXXVI TROFEO SOCIAL INTERCLUB', '2026-01-17', country='ES', sex='M')
        listed = rfec_entry('XXXVII TROFEO SOCIAL INTERCLUB', '2027-01-16', category='1.25.5 · Elite, Junior, Master 30')
        linked = run_plan([listed], [old], nc.RFEC())['newEditions'][0]['newEdition']
        self.assertEqual((linked['source2026Id'], linked['openRace']), ('ES-RFEC-9', 1))

    def test_belgian_plain_womens_class_needs_junior_in_the_name(self):
        reader = nc.CyclingVlaanderen()
        def cv(name, code):
            return {**rfec_entry(name, '2027-05-30', category=code, sexes=('U19W',), place=''), 'sourceUrl': CV_URL, 'calendarUrl': CV_URL}
        self.assertEqual(run_plan([cv('HEIDE-LINTER (VB)', '1.16')], [], reader)['newEditions'], [])
        self.assertEqual(len(run_plan([cv('BK WEG VROUWEN JUNIOREN - HULDENBERG (VB)', '1.16J')], [], reader)['newEditions']), 1)
        self.assertEqual(run_plan([cv('BK TIJDRIJDEN MEISJES U17 - TONGEREN (LB)', '1.16J')], [], reader)['newEditions'], [])
        tt = run_plan([cv('BK TIJDRIJDEN VROUWEN JUNIOREN - TONGEREN (LB)', '1.16')], [], reader)['newEditions'][0]['newEdition']
        self.assertEqual(tt['type'], 'Time trial')

    def test_possible_duplicates_and_uci_men_races_are_not_added(self):
        known = race('uci-2027-1', 'Vuelta a Sevilla Junior', '2027-03-13', country='ES', sex='U19M', place='ESTEPA')
        out = run_plan([rfec_entry('CHALLENGE GP LHOIST', '2027-03-13')], [known], nc.RFEC())
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(out['review'][0]['category'], 'identity_conflict')
        out = run_plan([rfec_entry('VUELTA A CANTABRIA UCI', '2027-09-03', category='2.1.MJ · Junior', uci=True)], [], nc.RFEC())
        self.assertEqual((out['newEditions'], out['stats']['RFEC']['leftToUciCalendar']), ([], 1))
        women = run_plan([rfec_entry('CLASICA JAEN WOMAN', '2027-02-14', category='1.1 WJ · Junior fem.', sexes=('U19W',), uci=True)], [], nc.RFEC())
        # The UCI Women Junior calendar reader owns UCI women's races too.
        self.assertEqual((women['newEditions'], women['stats']['RFEC']['leftToUciCalendar']), ([], 1))

    def test_same_name_on_consecutive_days_is_one_race(self):
        out = run_plan([rfec_entry('CHALLENGE VUELTA AL PROVENIR DE EXTREMADURA JUNIOR', '2027-02-13', eid='1'),
                        rfec_entry('CHALLENGE VUELTA AL PROVENIR DE EXTREMADURA JUNIOR', '2027-02-14', eid='2')], [], nc.RFEC())
        new = out['newEditions'][0]['newEdition']
        self.assertEqual((len(out['newEditions']), new['date'], new['enddate'], new['type']), (1, '2027-02-13', '2027-02-14', 'Stage race'))

    def test_same_name_on_unrelated_dates_is_left_for_a_person(self):
        out = run_plan([rfec_entry('COPA DE ESPAÑA JUNIOR', '2027-04-04', eid='1'),
                        rfec_entry('COPA DE ESPAÑA JUNIOR', '2027-06-04', eid='2')], [], nc.RFEC())
        self.assertEqual(out['newEditions'], [])
        self.assertEqual(len(out['unmatched']), 2)

    def test_readers_capture_the_venue(self):
        entries, _ = nc.FCI().parse(FCI_PAGE, FCI_URL)
        first = next(e for e in entries if e['eventId'] == '183420')
        self.assertEqual((first['place'], first['region']), ('LOC. CERBAIA', 'TOSCANA'))
        rfec = {e['eventId']: e for e in nc.RFEC().parse(RFEC_PAGE, RFEC_URL)[0]}
        self.assertEqual((rfec['35336']['place'], rfec['35336']['region']), ('VALENCIA', 'ALICANTE'))
        cv = {e['eventId']: e for e in nc.CyclingVlaanderen().parse(CV_BODY, CV_URL)[0]}
        self.assertEqual((cv['15344']['place'], cv['15344']['region']), ('RETIE', 'Antwerpen'))


class EventPagesCoveredByCalendar(unittest.TestCase):
    """A Swiss/EJL event page whose race the national calendar listed today is not a reader gap."""
    swiss = nc.SwissCycling()

    def calendars(self):
        entry = nc._entry(eventId='9667', name='GP Example', date='2027-04-10', sexes={'U19M'},
                          sourceUrl='https://www.swiss-cycling.ch/de/veranstaltungen/kalender/?race=9667&discipline=strasse&complete_year=true')
        ejl = nc._entry(eventId='330', name='Tartu tänavasõit', date='2027-05-01', sexes={'U19M', 'U19W'},
                        sourceUrl='https://ejl.ee/voistlus/330')
        return {'Swiss Cycling': {'reader': self.swiss, 'entries': [entry]}, 'EJL': {'reader': nc.EJL(), 'entries': [ejl]}}

    def test_listed_event_pages_are_covered_in_any_parameter_order(self):
        events = nc.event_sources(self.calendars())
        self.assertEqual(nc.covered('https://www.swiss-cycling.ch/de/veranstaltungen/kalender/?discipline=strasse&race=9667&complete_year=true', events), 'Swiss Cycling')
        self.assertEqual(nc.covered('https://ejl.ee/voistlus/330/', events), 'EJL')

    def test_unlisted_pages_and_runs_without_calendars_stay_reader_gaps(self):
        events = nc.event_sources(self.calendars())
        self.assertIsNone(nc.covered('https://www.swiss-cycling.ch/de/veranstaltungen/kalender/?race=9999&discipline=strasse&complete_year=true', events))
        self.assertIsNone(nc.covered('https://ejl.ee/voistlus/330'))
        self.assertIsNone(nc.covered('not a url', events))

    def test_whole_calendar_links_are_still_covered_without_events(self):
        self.assertEqual(nc.covered('https://www.swiss-cycling.ch/de/veranstaltungen/kalender/?discipline=strasse&y=2027&complete_year=true'), 'Swiss Cycling')
