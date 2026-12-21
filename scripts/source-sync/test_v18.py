"""V18: Portugal (FPC), Ireland and Northern Ireland, Baden-Württemberg, Romania/Bulgaria, Slovenia/Croatia, North Macedonia."""
import pinned_season  # noqa: F401  (first: sets the season)
import json
import unittest

import national_calendars as nc
from confirmations import edition, identity
from core import normalized
from test_national_calendars import race

NOW = '2026-12-21T00:00:00Z'


def run(reader, entries, races, pages=1):
    calendars = {reader.name: {'reader': reader, 'entries': entries, 'pages': pages, 'errors': []}}
    return nc.plan(calendars, races, NOW, edition)


def known(rid, name, country, sex, date, enddate=None, **extra):
    return {**race(rid, name, date, country, sex), 'enddate': enddate or date, 'bucket': 'confirmed', **extra}


class StubFetcher:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, previous, headers=None, data=None):
        self.calls.append((url, data))
        return {'body': self.pages[url], 'redirectedHost': False}


class Transliteration(unittest.TestCase):
    def test_cyrillic_names_stay_different_races(self):
        self.assertEqual(normalized('Трофеј Прилеп'), 'trofej prilep')
        self.assertEqual(normalized('Купа Каблешково'), 'kupa kableshkovo')
        self.assertEqual(normalized('Šmarje – Čatež'), 'smarje catez')  # Latin names as before
        a, b = ({'name': n, 'countryCode': 'MK', 'sex': 'M'} for n in ('Трофеј Прилеп', 'Ридско - Водно'))
        self.assertNotEqual(identity(a), identity(b))


def pt_row(start, end, name, place, cls, link=''):
    link = f"<a onclick=\"pagina_ver('https://www.fpciclismo.pt/pagina/{link}')\">+</a>" if link else ''
    return (f'<tr class="odd">\n<th scope="row" style="text-align: center">{start}</th>\n<th scope="row" style="x">{end}</th>\n'
            f'<td style="x">{name}</td>\n<td>{place}</td>\n<td>{cls}</td>\n\n<td>AC Minho</td>\n<td>{link}</td></tr>')


def pt_page(*rows):
    return '<form method="post" name="site"><select name="epoca_site"></select></form><table>' + ''.join(rows) + '</table>'


class Portugal(unittest.TestCase):
    def parse(self, *rows):
        return nc.FPC().parse(pt_page(*rows), nc.FPC.PAGE)[0]

    def test_classes_places_links_and_cancellations(self):
        got = self.parse(
            pt_row('06-03-2027', '06-03-2027', 'Prova de Abertura Juniores', 'Fafe', '1.14', 'prova-de-abertura-prova'),
            pt_row('17-04-2027', '17-04-2027', '1ª Taça de Portugal Esperanças', 'a definir', '1.13'),
            pt_row('27-08-2027', '29-08-2027', '6ª Volta a Portugal Feminina Sub19', 'Santarém', '2.19'),
            pt_row('16-05-2027', '16-05-2027', '4ª Taça de Portugal Feminina', 'TBC', '1.19'),
            pt_row('25-06-2027', '27-06-2027', 'Campeonato Nacional de Estrada - Elite/Sub23/Sub19', 'a definir', 'CN'),
            pt_row('19-06-2027', '20-06-2027', 'Campeonato Nacional Masters', '', 'CN'),
            pt_row('08-05-2027', '09-05-2027', 'Campeonato Nacional de Pista - sub17 - sub19 - elites', '', 'Pista'),
            pt_row('13-02-2027', '13-02-2027', 'Figueira Champions Classic', 'Figueira da Foz', '1.Pro'),
            pt_row('16-04-2027', '19-04-2027', 'GP Azores - Anulada / Canceled', '', '2.14'),
            pt_row('06-03-2026', '06-03-2026', 'Last season', 'Fafe', '1.14'))
        self.assertEqual([e['name'] for e in got][-1], 'GP Azores')
        by = {e['name']: e for e in got}
        self.assertNotIn('Last season', by)
        opening = by['Prova de Abertura Juniores']
        self.assertEqual((opening['sexes'], opening['confirmedOnly'], opening['road']), ({'U19M'}, set(), True))
        self.assertEqual(opening['sourceUrl'], 'https://www.fpciclismo.pt/pagina/prova-de-abertura-prova')
        cup = by['1ª Taça de Portugal Esperanças']
        # The place is open; the link of the row before is not this row's link.
        self.assertEqual((cup['place'], cup['confirmedOnly'], cup['sourceUrl']), ('', {'U19M'}, nc.FPC.PAGE))
        self.assertEqual(by['6ª Volta a Portugal Feminina Sub19']['confirmedOnly'], set())
        self.assertEqual(by['4ª Taça de Portugal Feminina']['confirmedOnly'], {'U19W'})
        self.assertEqual(by['Campeonato Nacional de Estrada - Elite/Sub23/Sub19']['sexes'], {'U19M', 'U19W'})
        self.assertEqual(by['Campeonato Nacional Masters']['sexes'], set())
        self.assertFalse(by['Campeonato Nacional de Pista - sub17 - sub19 - elites']['road'])
        self.assertEqual(by['Figueira Champions Classic']['sexes'], set())
        self.assertTrue(by['GP Azores']['cancelled'])
        with self.assertRaises(ValueError):
            nc.FPC().parse('<html>maintenance</html>', nc.FPC.PAGE)

    def test_the_season_is_asked_for_with_the_page_form_and_read_as_windows_1252(self):
        page = pt_page(pt_row('19-09-2027', '19-09-2027', 'Prémio João Almeida – D’Ossa', 'Caldas da Rainha', '1.14'))
        fetcher = StubFetcher({nc.FPC.PAGE: page.encode('cp1252')})
        results, review = nc.read_calendars(fetcher, (nc.FPC(),))
        self.assertEqual(review, [])
        self.assertIn(b'epoca_site=2027&epoca_site2=2027', fetcher.calls[0][1])
        self.assertEqual(results['FPC']['entries'][0]['name'], 'Prémio João Almeida – D’Ossa')

    def test_names_across_seasons(self):
        for before, now in (('1ª Taça de Portugal Sub19 / CRI - Troféu José Poeira', 'Troféu José Poeira - 1ª TP Sub19'),
                            ('2ª Taça de Portugal Sub19 - Troféu José Poeira', 'Troféu José Poeira - 2ªTP Sub19'),
                            ('36º Grande Prémio do Minho', 'GP Minho - Sub19'),
                            ('GP Terras de Trás os Montes - Sub19', 'GP Terras Trás-os-Montes'),
                            ('Prémio Ribeiro da Silva', 'GP Ribeiro da Silva - Esperanças'),
                            ('5ª Volta a Portugal Sub19 Femininas', '6ª Volta a Portugal Feminina Sub19'),
                            ('GP Azores - Anulada / Canceled', 'GP Azores')):
            self.assertEqual(nc.race_key('PT', before), nc.race_key('PT', now), now)
        keys = [nc.race_key('PT', f'{n}ª Taça de Portugal {kind}') for n in (1, 2) for kind in ('Sub19', 'Sub17', 'Esperanças', 'Feminina')]
        self.assertEqual(len(set(keys)), 8)

    def test_a_cup_round_keeps_its_number_moves_place_and_may_move_far(self):
        races = [known('PT-1', '4ª Taça de Portugal Sub19', 'PT', 'M', '2026-05-03', place='Fafe', lat=41.4, lon=-8.1),
                 known('PT-2', '5ª Taça de Portugal Sub19', 'PT', 'M', '2026-08-09', place='Anadia', lat=40.4, lon=-8.4),
                 known('PT-3', '3ª Taça de Portugal Feminina', 'PT', 'Ž', '2026-04-19', place='Grandola', lat=38.1, lon=-8.5),
                 known('PT-4', '4ª Taça de Portugal Feminina', 'PT', 'Ž', '2026-05-31', place='Maia', bucket='review')]
        out = run(nc.FPC(), self.parse(pt_row('02-05-2027', '02-05-2027', '4ª Taça de Portugal Sub19', 'a definir', '1.14'),
                                       pt_row('12-06-2027', '12-06-2027', '5ª Taça de Portugal Sub19', 'Penafiel', '1.14'),
                                       pt_row('11-04-2027', '11-04-2027', '3ª Taça de Portugal Feminina', 'Grândola', '1.19'),
                                       pt_row('16-05-2027', '16-05-2027', '4ª Taça de Portugal Feminina', 'a definir', '1.19')), races)
        added = {a['newEdition']['source2026Id']: a['newEdition'] for a in out['newEditions']}
        self.assertEqual(sorted(added), ['PT-1', 'PT-2', 'PT-3'])  # an unconfirmed women's cup race is not continued
        self.assertEqual((added['PT-1']['place'], added['PT-1']['lat']), ('', None))
        self.assertEqual((added['PT-2']['place'], added['PT-2']['date'], added['PT-2']['lon']), ('Penafiel', '2027-06-12', None))
        self.assertEqual((added['PT-3']['place'], added['PT-3']['lat']), ('Grandola', 38.1))

    def test_new_junior_races_and_the_championship(self):
        out = run(nc.FPC(), self.parse(pt_row('19-09-2027', '19-09-2027', 'Prémio João Almeida', 'Caldas da Rainha', '1.14'),
                                       pt_row('25-06-2027', '27-06-2027', 'Campeonato Nacional de Estrada - Elite/Sub23/Sub19', 'a definir', 'CN'),
                                       pt_row('01-05-2027', '02-05-2027', 'Taça das Mulheres', 'Porto', '1.19')), [])
        added = sorted((r['date'], r['enddate'], r['sex'], r['type'], r['country']) for r in (a['newEdition'] for a in out['newEditions']))
        self.assertEqual({a['newEdition']['status'] == nc.CHAMPIONSHIP_STATUS for a in out['newEditions'] if 'Nacional' in a['newEdition']['name']}, {True})
        self.assertEqual(added, [('2027-06-25', '2027-06-27', 'U19M', 'Road race', 'Portugalska'),
                                 ('2027-06-25', '2027-06-27', 'U19W', 'Road race', 'Portugalska'),
                                 ('2027-09-19', '2027-09-19', 'U19M', 'Road race', 'Portugalska')])
        self.assertEqual([u['name'] for u in out['unmatched']], ['Taça das Mulheres'])

    def test_a_place_decided_later_is_filled_in(self):
        target = known('confirmed-2027-x', '4ª Taça de Portugal Sub19', 'PT', 'M', '2027-05-02', place='')
        out = run(nc.FPC(), self.parse(pt_row('02-05-2027', '02-05-2027', '4ª Taça de Portugal Sub19', 'Viseu', '1.14')), [target])
        self.assertEqual(out['newEditions'], [])
        confirmed, history = {target['id']: dict(target)}, {'changes': []}
        self.assertEqual(nc.fill_places(confirmed, out['places'], NOW, history), [target['id']])
        self.assertEqual(confirmed[target['id']]['place'], 'Viseu')
        self.assertEqual((history['changes'][0]['before']['place'], history['changes'][0]['after']['place']), ('', 'Viseu'))
        self.assertEqual(nc.fill_places(confirmed, out['places'], NOW, history), [])  # a known place is never overwritten


def ie_event(date, name, county, eid, kind='Road Race', status='DRAFT'):
    return {'eventDate': date, 'eventName': name, 'eventType': 'COMPETITIVE', 'eventCategory': 'Road', 'eventSubCategory': kind,
            'county': county, 'eventId': eid, 'status': status}


class Ireland(unittest.TestCase):
    IE, GB = nc.CyclingIreland('Cycling Ireland', 'IE'), nc.CyclingIreland('Cycling Ireland (Ulster)', 'GB')

    def read(self, reader, *events):
        body = json.dumps({'totalPages': 5, 'data': list(events)})
        return reader.finalize(reader.parse(body, reader.seeds()[0])[0])

    def test_stages_are_one_race_and_league_rounds_are_not(self):
        got = self.read(self.IE, *(ie_event(f'{d:02d}/07/2027', f'Junior Tour of Ireland - Stage {d - 5}', 'Clare', 'TOUR1') for d in range(6, 12)),
                        ie_event('01/05/2027', "O'Leary Stone Kanturk 3-day - SENIORS  Stage 1", 'Cork', 'KANT1'),
                        ie_event('02/05/2027', "O'Leary Stone Kanturk 3-day - SENIORS T T", 'Cork', 'KANT1', 'Time Trial'),
                        ie_event('02/05/2027', "O'Leary Stone Kanturk 3-day - SENIORS STAGE 3", 'Cork', 'KANT1'),
                        ie_event('03/05/2027', "O'Leary Stone Kanturk 3-day - SENIORS  STAGE 4", 'Cork', 'KANT1'),
                        ie_event('01/01/2027', 'Test', 'Galway', 'TEST1', status='ARCHIVED'))
        self.assertEqual([(e['name'], e['date'], e['enddate'], e['eventId']) for e in got],
                         [("O'Leary Stone Kanturk 3-day", '2027-05-01', '2027-05-03', 'KANT1'),
                          ('Junior Tour of Ireland', '2027-07-06', '2027-07-11', 'TOUR1')])
        rounds = self.read(self.GB, ie_event('06/05/2027', 'EMSS 2027 - EMSS Round 1', 'Antrim', 'EMSS1', 'Time Trial'),
                           ie_event('20/05/2027', 'EMSS 2027 - EMSS Round 2', 'Antrim', 'EMSS1', 'Time Trial'))
        self.assertEqual([(e['eventId'], e['date']) for e in rounds], [('EMSS1', '2027-05-06'), ('EMSS1-0520', '2027-05-20')])

    def test_counties_decide_the_country_and_both_readers_share_one_request(self):
        events = [ie_event('05/05/2027', 'Armagh Criterium', 'Armagh', 'ARMA1', 'Criterium'), ie_event('20/03/2027', 'Lucan GP', 'Dublin 22', 'LUCA1')]
        fetcher = StubFetcher({self.IE.seeds()[0]: json.dumps({'data': events}).encode()})
        results, _ = nc.read_calendars(fetcher, (self.IE, self.GB))
        self.assertEqual({n: [e['name'] for e in r['entries']] for n, r in results.items()},
                         {'Cycling Ireland': ['Lucan GP'], 'Cycling Ireland (Ulster)': ['Armagh Criterium']})
        self.assertEqual(len(fetcher.calls), 1)

    def test_only_confirmed_junior_races_continue_and_the_rest_is_counted(self):
        races = [known('IE-1', 'Seamus Kennedy Memorial', 'IE', 'M/Ž', '2026-03-01', place='Meath Leinster', lat=53.6, lon=-6.6),
                 known('IE-2', 'Lacey Cup', 'IE', 'M/Ž', '2026-03-08', bucket='review'),
                 known('IE-3', 'Time Trial National Championship — Junior Men', 'IE', 'M', '2026-06-25', place='Connacht'),
                 known('IE-4', 'Time Trial National Championship — Junior Women', 'IE', 'Ž', '2026-06-25', place='Connacht')]
        out = run(self.IE, self.read(self.IE, ie_event('28/02/2027', 'Seamus Kennedy Memorial Road Race', 'Meath', 'SEAM1'),
                                     ie_event('07/03/2027', 'Lacey Cup 2027', 'Kerry', 'LACE1'),
                                     ie_event('24/06/2027', '2027 Cycling Ireland TT National Championships', 'Monaghan', 'NATT1', 'Time Trial'),
                                     ie_event('26/08/2027', '2027 Cycling Ireland Masters TT National Championships', 'Dublin', 'MAST1', 'Time Trial'),
                                     ie_event('17/04/2027', 'Lucan CRC Youth Races', 'Dublin', 'YOUT1')), races)
        added = [a['newEdition'] for a in out['newEditions']]
        self.assertEqual([(r['source2026Id'], r['sex'], r['place'], r['lat']) for r in added],
                         [('IE-1', 'M/Ž', 'Meath Leinster', 53.6), ('IE-3', 'M', 'Monaghan', None), ('IE-4', 'Ž', 'Monaghan', None)])
        self.assertEqual(added[0]['officialEventId'], 'IE-CI-SEAM1')
        self.assertEqual(out['unmatched'], [])
        self.assertEqual(out['stats']['Cycling Ireland']['withoutCategory'], 2)  # Lacey Cup, for each sex


    def test_championship_days_are_marked_as_the_whole_event(self):
        races = [known('IE-5', 'Road Race National Championship — Junior Women', 'IE', 'Ž', '2026-06-28', type='Etapna dirka')]
        out = run(self.IE, self.read(self.IE, *(ie_event(f'{d}/06/2027', f'National TT and Road Race Championships 2027 - Day {d - 25}', 'Monaghan', 'NATR1')
                                                for d in (26, 27))), races)
        new = out['newEditions'][0]['newEdition']
        self.assertEqual((new['date'], new['enddate'], new['type'], new['status']), ('2027-06-26', '2027-06-27', 'Road race', nc.CHAMPIONSHIP_STATUS))


class Germany(unittest.TestCase):
    PDF = 'https://wrsv.de/fileadmin/wrsv/downloads/Downloads_Strasse_Bahn/Renntermine_2027_BAWUE_zusammengefuehrt-V30.11.2026.pdf'

    def read(self, pdf, data):
        reader = nc.BadenWuerttemberg()
        reader.transcription = lambda: data
        page = f'<a href="/fileadmin/other.pdf">x</a><a href="{pdf[len("https://wrsv.de"):]}">Renntermine</a>'.encode()
        return reader, nc.read_calendars(StubFetcher({reader.PAGE: page}), (reader,))

    DATA = {'pdfUrl': PDF, 'entries': [
        {'date': '2027-03-29', 'name': '51. Rund um Schönaich', 'knownAs': '50. Rund um Schönaich - 1. Lauf zur Bundesliga Junioren',
         'category': 'STR RR · BL Junioren', 'sex': ['U19M', 'U19W'], 'place': 'Schönaich'},
        {'date': '2027-05-15', 'name': '52. Wyhler Radrennen', 'category': 'STR KRIT · KTC', 'sex': ['U19M', 'U19W'], 'place': 'Wyhl'}]}

    def test_the_transcription_counts_only_for_the_linked_pdf(self):
        _, (results, review) = self.read(self.PDF, self.DATA)
        self.assertEqual((len(results['Baden-Württemberg']['entries']), review), (2, []))
        _, (results, review) = self.read(self.PDF.replace('V30.11', 'V15.01'), self.DATA)
        self.assertEqual(results['Baden-Württemberg']['entries'], [])
        self.assertEqual(review[0]['category'], 'pdf_2027_review')
        self.assertIn('bawue-calendar-2027.json', review[0]['reason'])

    def test_known_races_continue_and_only_a_junior_row_adds_a_race(self):
        reader, (results, _) = self.read(self.PDF, self.DATA)
        races = [known('DE-1-Ž', '50. Rund um Schönaich - 1. Lauf zur Bundesliga Junioren', 'DE', 'Ž', '2026-04-06')]
        out = run(reader, results['Baden-Württemberg']['entries'], races)
        self.assertEqual([(a['newEdition']['name'], a['newEdition']['sex'], a['newEdition']['source2026Id']) for a in out['newEditions']],
                         [('51. Rund um Schönaich', 'Ž', 'DE-1-Ž'), ('51. Rund um Schönaich', 'U19M', '')])
        # A later run finds both races again and adds nothing.
        again = run(reader, results['Baden-Württemberg']['entries'], races + [a['newEdition'] for a in out['newEditions']])
        self.assertEqual((again['newEditions'], again['stats']['Baden-Württemberg']['matchedExisting2027']), ([], 2))

    def test_the_stored_transcription_is_valid(self):
        reader = nc.BadenWuerttemberg()
        data = reader.transcription()
        entries = reader.transcribed_entries(data)
        self.assertEqual(data['pdfUrl'], self.PDF)
        self.assertGreaterEqual(len(entries), 20)
        self.assertEqual(sorted(e['date'] for e in entries), [e['date'] for e in entries])
        self.assertIn('Schönaich', entries[0]['name'])  # read as UTF-8 on every system
        with self.assertRaises(ValueError):
            reader.transcribed_entries({'pdfUrl': self.PDF, 'entries': [{'date': '2027-06-06', 'name': 'X', 'sex': ['U19M', 'U17']}]})


def tribe(eid, title, start, end, *categories, host='federatiadeciclism.ro'):
    return {'id': eid, 'title': title, 'url': f'https://{host}/calendar/e-{eid}/', 'start_date': f'{start} 00:00:00',
            'end_date': f'{end} 23:59:59', 'categories': [{'name': c} for c in categories], 'venue': []}


class RomaniaBulgaria(unittest.TestCase):
    RO = next(r for r in nc.READERS if r.name == 'FRC')
    BG = next(r for r in nc.READERS if r.name == 'BCU')

    def test_series_labels_change_every_year(self):
        body = json.dumps({'total_pages': 2, 'events': [
            tribe(1, 'CR Sosea #4 | Turul Ciclist al Clujului Trofeul Ardealului', '2027-07-24', '2027-07-25', 'CR Sosea'),
            tribe(2, 'Cupa Primaverii MTB Etapa 1', '2027-03-13', '2027-03-13', 'Cupa Primaverii', 'MTB XCO'),
            tribe(3, 'Sibiu Cycling Tour UCI 2.1', '2027-07-03', '2027-07-06', 'Sosea'),
            tribe(4, 'CR Sosea Copii #3 | Aero Velo Mania', '2027-09-05', '2027-09-05', 'CR Sosea Copii'),
            tribe(5, 'Elsewhere', '2027-09-05', '2027-09-05', 'Sosea', host='example.com')]})
        entries, more = self.RO.parse(body, self.RO.seeds()[0])
        self.assertEqual(more, [self.RO.page_url(2)])
        self.assertEqual({e['eventId']: (e['road'], e['uci']) for e in entries},
                         {'1': (True, False), '2': (False, False), '3': (True, True), '4': (False, False)})
        races = [known('RO-1', 'CR Șosea Seniori #2 / Turul Ciclist al Clujului & Trofeul Ardealul, ediția a XII-a', 'RO', 'M', '2026-07-11', '2026-07-12')]
        out = run(self.RO, entries, races)
        self.assertEqual([(a['newEdition']['source2026Id'], a['newEdition']['date'], a['newEdition']['enddate']) for a in out['newEditions']],
                         [('RO-1', '2027-07-24', '2027-07-25')])
        self.assertEqual(out['unmatched'], [])

    def test_bulgarian_names_and_an_empty_season(self):
        entries, _ = self.BG.parse(json.dumps({'events': [
            tribe(7, 'Купа Каблешково | ДК', '2027-03-27', '2027-03-27', 'Шосе', host='cycling.bg'),
            tribe(8, 'Купа Поморие | ДК', '2027-05-06', '2027-05-06', 'Шосе', host='cycling.bg')]}), self.BG.seeds()[0])
        out = run(self.BG, entries, [known('BG-1', 'Купа Каблешково | ДК', 'BG', 'M', '2026-03-28')])
        self.assertEqual([a['newEdition']['source2026Id'] for a in out['newEditions']], ['BG-1'])
        results, review = nc.read_calendars(StubFetcher({self.BG.seeds()[0]: b'{"events": [], "total_pages": 0}'}), (self.BG,))
        self.assertTrue(results['BCU']['unpublished'])
        self.assertEqual(review, [])


def si_card(eid, day, mon, name, leagues, country='SLOVENIJA', sport='Cestno kolesarstvo', place='Kranj'):
    chips = ''.join(f'<span class="kc-chip">{c}</span>' for c in leagues)
    return (f'<article id="event_{eid}" class="kc-card kc-card--closed" data-match="{eid}"><div class="kc-card__date">'
            f'<span class="kc-card__day">{day}</span> <span class="kc-card__mon">{mon}</span></div>'
            f'<span class="kc-tag">{sport}</span>{chips}<span class="kc-place"><svg><path d="M"/></svg> <span>{place}</span>\n'
            f'<img src="https://prijavim.se/assets/img/x.jpg" alt="{country}" width="20"></span>'
            f'<h3 class="kc-card__title">\n<a href="https://prijavim.se/calendar/checkings/{eid}/x" title="t">{name}</a></h3></article>')


class SloveniaCroatia(unittest.TestCase):
    SI = next(r for r in nc.READERS if r.name == 'KZS')
    HR = next(r for r in nc.READERS if r.name == 'HBS')
    JUNE = 'https://prijavim.se/calendar/period/2027-06'
    PAGE = '<section id="kc-view-list">' + ''.join((
        si_card(1, 12, 'JUN', '49. Trofej Učka Open', ['OCK  - Člani', 'OCK - Dečki'], 'CROATIA', place='Veprinac'),
        si_card(2, 20, 'JUN', 'VN IDRIJE 18.6. - 20.6.2027', ['OCK - ženske']),
        si_card(3, 6, 'JUN', '48. maraton OKOLI POHORJA 2027', ['Slovenija kolesari']),
        si_card(4, 13, 'JUN', 'Pokal novih 2027', ['OCK - Dečki', 'OCK  - mladinci']),
        si_card(5, 5, 'JUN', 'XCO Samobor 2027', ['HBS - MTB'], 'CROATIA', 'MTB'),
        si_card(6, 1, 'JUL', 'Wrong month', ['OCK - mladinci']))) + '</section>'

    def test_cards_by_country_and_date_ranges(self):
        si, _ = self.SI.parse(self.PAGE, self.JUNE)
        hr, _ = self.HR.parse(self.PAGE, self.JUNE)
        self.assertEqual([(e['eventId'], e['date'], e['enddate'], e['road']) for e in si],
                         [('2', '2027-06-18', '2027-06-20', True), ('3', '2027-06-06', '2027-06-06', False), ('4', '2027-06-13', '2027-06-13', True)])
        self.assertEqual([(e['eventId'], e['place'], e['road']) for e in hr], [('1', 'Veprinac', True), ('5', 'Kranj', False)])
        with self.assertRaises(ValueError):
            self.SI.parse('<html>login</html>', self.JUNE)

    def test_leagues_of_the_event_page_decide(self):
        entry = self.HR.parse(self.PAGE, self.JUNE)[0][0]
        body = ('<h1>49. Trofej Učka Open</h1><li><svg/><span>OCK  - Člani</span></li><li><span>OCK - mladinci</span></li>'
                '<li><span>HBS - cestovni</span></li>')
        detail = self.HR.parse_detail(body, entry)
        self.assertEqual((detail['sexes'], detail['classes']), ({'U19M', 'U19W'}, ['HBS - cestovni', 'OCK - mladinci', 'OCK - Člani']))
        self.assertEqual(self.HR.parse_detail(body.replace('OCK - mladinci', 'OCK - Dečki').replace('HBS - cestovni', ''), entry)['sexes'], set())
        self.assertIsNone(self.HR.parse_detail('<h1>Another race</h1>', entry))

    def test_a_junior_league_race_is_new_for_men_and_a_known_race_continues_for_both(self):
        entries = self.SI.parse(self.PAGE, self.JUNE)[0]
        for e in entries:
            e['category'] += ' · OCK - mladinci' if e['eventId'] == '4' else ''
            e['sexes'] = {'4': {'U19M', 'U19W'}, '2': {'U19W'}}.get(e['eventId'], set())
        out = run(self.SI, entries, [known('SI-1', 'VN IDRIJE 8.-10.5.2026', 'SI', 'Ž', '2026-06-19', '2026-06-21')])
        self.assertEqual([(a['newEdition']['name'], a['newEdition']['sex'], a['newEdition']['source2026Id']) for a in out['newEditions']],
                         [('VN IDRIJE 18.6. - 20.6.2027', 'Ž', 'SI-1'), ('Pokal novih 2027', 'U19M', '')])
        hr = self.HR.parse(self.PAGE, self.JUNE)[0]
        out = run(self.HR, hr, [known('HR-1', '48. Trofej Učka Open – NP cestovni uspon', 'HR', 'M/Ž', '2026-06-13')])
        self.assertEqual([(a['newEdition']['sex'], a['newEdition']['officialEventId']) for a in out['newEditions']], [('M/Ž', 'HR-HBS-1')])


class NorthMacedonia(unittest.TestCase):
    def test_categories_disciplines_and_seasons(self):
        reader = nc.CFM()
        rows = [{'id': 50, 'name': 'Трофеј Прилеп', 'discipline': 1, 'discipline_name': 'Друмски', 'categories': [1, 5, 6], 'date': '2027-09-11',
                 'location': 'Прилеп', 'foreign_race': False},
                {'id': 51, 'name': 'Вело-крос', 'discipline': 3, 'categories': [5, 6], 'date': '2027-02-21', 'foreign_race': False},
                {'id': 52, 'name': 'Mediterranean Games', 'discipline': 1, 'categories': [1, 5], 'date': '2027-08-21', 'foreign_race': True},
                {'id': 16, 'name': 'Трофеј 11-ти Октомври', 'discipline': 1, 'categories': [5], 'date': '2026-10-11', 'foreign_race': False}]
        entries, more = reader.parse(json.dumps({'results': rows}), reader.seeds()[0])
        self.assertEqual(([(e['eventId'], e['road'], e['sexes']) for e in entries], more),
                         ([('50', True, {'U19M', 'U19W'}), ('51', False, {'U19M', 'U19W'}), ('52', False, {'U19M'})], []))
        out = run(reader, entries, [known('MK-1', 'Трофеј Прилеп', 'MK', 'M', '2026-09-12')])
        self.assertEqual([(a['newEdition']['sex'], a['newEdition']['source2026Id']) for a in out['newEditions']], [('M', 'MK-1'), ('U19W', '')])
        self.assertEqual(reader.parse(json.dumps({'results': rows[:3]}), reader.seeds()[0])[1], [reader.page_url(2)])


class Coverage(unittest.TestCase):
    def test_calendar_addresses_belong_to_their_readers(self):
        for url, name in (('https://www.fpciclismo.pt/calendario', 'FPC'),
                          ('https://eventmaster.ie/api/eventcycling/get-events?dateFrom=2026-01-01', 'Cycling Ireland'),
                          ('https://www.cyclingireland.ie/events/find-an-event/', 'Cycling Ireland'),
                          ('https://wrsv.de/sportarten/strasse/bahn/cyclocross/termine', 'Baden-Württemberg'),
                          ('https://cycling.bg/wp-json/tribe/events/v1/events?page=1', 'BCU'),
                          ('https://prijavim.se/calendar/period/2027-04', 'KZS'), ('https://cfm.org.mk/api/races/', 'CFM')):
            self.assertEqual(nc.covered(url), name)
        self.assertIsNone(nc.covered('https://prijavim.se/results/match/6317/x'))
        self.assertIsNone(nc.covered('https://www.fpciclismo.pt/pagina/prova-de-abertura-prova'))


if __name__ == '__main__':
    unittest.main()
