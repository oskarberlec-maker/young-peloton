"""V20: Greece, Cyprus, Lithuania and Luxembourg; moved, repeated, cancelled and withdrawn races; weekly FFC rechecks."""
import pinned_season  # noqa: F401  (first: sets the season)
import datetime as dt
import json
import unittest
from unittest import mock

import calendar_changes as cc
import federation_tables as ft
import national_calendars as nc
import notify
import pdf_evidence
import pdf_table
import scheduling
from confirmations import edition, identity
from core import normalized
from pdf_table import Word
from test_national_calendars import race, rfec_entry

NOW = '2026-12-23T00:00:00Z'


def run(reader, entries, races, now=NOW, **result):
    calendars = {reader.name: {'reader': reader, 'entries': entries, 'pages': 1, 'errors': [], **result}}
    return nc.plan(calendars, races, now, edition)


def published(out):
    return [item['newEdition'] for item in out['newEditions']]


def line(y, *cells):
    """Words of one table row: (left edge, text) per cell, 5 points a character, 2 between words."""
    words = []
    for x, text in cells:
        for part in text.split():
            words.append(Word(x, y, x + 5 * len(part), y + 9, part))
            x += 5 * len(part) + 2
    return words


class Transliteration(unittest.TestCase):
    def test_greek_names_stay_different_races(self):
        self.assertEqual(normalized('49ος ΓΥΡΟΣ ΘΥΣΙΑΣ'), '49os gyros thysias')
        self.assertEqual(normalized('Πανελλήνιο Πρωτάθλημα Δρόμου'), 'panellinio protathlima dromoy')
        self.assertEqual(normalized('Трофеј Прилеп'), 'trofej prilep')  # Cyrillic as before
        a, b = ({'name': n, 'countryCode': 'GR', 'sex': 'M'} for n in ('ΓΥΡΟΣ ΘΥΣΙΑΣ', 'ΓΥΡΟΣ ΚΟΡΩΝΗΣ'))
        self.assertNotEqual(identity(a), identity(b))


class PDFTable(unittest.TestCase):
    MARKUP = ('<doc><page width="842.0" height="595.0">\n<word xMin="114.1" yMin="233.0" xMax="150.2" yMax="242.0">28.3.2027</word>\n'
              '<word xMin="181.0" yMin="233.0" xMax="199.0" yMax="242.0">A&amp;B</word>\n</page>\n<page width="1" height="1">\n</page></doc>')

    def test_words_of_every_page(self):
        pages = pdf_table.parse_words(self.MARKUP)
        self.assertEqual([w.text for w in pages[0]], ['28.3.2027', 'A&B'])
        self.assertEqual((pages[0][0].x0, pages[1]), (114.1, []))

    def test_extraction_keeps_its_limits(self):
        def fake(command, **options):
            self.assertEqual(command[:4], ['prlimit', '--as=268435456', '--cpu=10', '--fsize=2097152'])
            self.assertEqual([o for o in command if o in ('-raw', '-bbox')], ['-raw', '-bbox'])
            with open(command[-1], 'w', encoding='utf-8') as output:
                output.write(self.MARKUP)
            return mock.Mock(returncode=0)
        with mock.patch.object(pdf_evidence.shutil, 'which', return_value='/usr/bin/x'), \
                mock.patch.object(pdf_evidence.subprocess, 'run', side_effect=fake):
            self.assertIn('28.3.2027', pdf_table.pdf_markup(b'%PDF-1.7'))
        with self.assertRaises(ValueError):
            pdf_table.pdf_markup(b'<html>')

    def test_a_pdf_answer_goes_to_the_table_reader(self):
        reader = ft.EOP()
        document = 'https://hellenic-cycling.gr/wp-content/uploads/2026/12/ΑΓΩΝΙΣΤΙΚΟ-ΠΡΟΓΡΑΜΜΑ-2027-2.2.pdf'
        bodies = {reader.PAGE: f'<a href="{document}">2027</a>'.encode(), document: b'%PDF-1.7'}
        fetcher = mock.Mock(get=lambda url, previous, **k: {'body': bodies[url], 'redirectedHost': False})
        with mock.patch.object(nc, 'pdf_markup', return_value=''), \
                mock.patch.object(nc, 'parse_words', return_value=[line(20, (114, '28.3.2027'), (181, '49ος ΓΥΡΟΣ ΘΥΣΙΑΣ'), (463, 'ΕΛΙΤ Α/Γ - K19'))]):
            results, review = nc.read_calendars(fetcher, [reader])
        self.assertEqual([e['name'] for e in results['EOP']['entries']], ['49ος ΓΥΡΟΣ ΘΥΣΙΑΣ'])
        self.assertEqual((results['EOP']['pages'], review), (2, []))
        # A new layout gives no rows: a person is told, nothing is guessed.
        with mock.patch.object(nc, 'pdf_markup', return_value=''):
            results, review = nc.read_calendars(fetcher, [ft.EOP()])
        self.assertEqual((results['EOP']['entries'], [r['category'] for r in review]), ([], ['pdf_2027_review']))

    def test_a_small_calendar_that_turns_empty_is_reported(self):
        reader = ft.CCF()
        fetcher = mock.Mock(get=lambda url, previous, **k: {'body': b'<p></p>', 'redirectedHost': False})
        for before, warnings in ((8, 1), (0, 0)):
            results, review = nc.read_calendars(fetcher, [reader], previous={'CCF': {'entries': before}})
            self.assertEqual((results['CCF']['unpublished'], len(review)), (True, warnings))


class Greece(unittest.TestCase):
    SHORT = [line(20, (114, '28.3.2027'), (181, '49ος ΓΥΡΟΣ ΘΥΣΙΑΣ (ΑΝΑΠΤΥΞΙΑΚΟΣ)'), (463, 'ΕΛΙΤ Α/Γ - K19')) +
             line(40, (114, '23-25.4.2027'), (181, 'ΠΑΝΕΛΛΗΝΙΟ ΠΡΩΤΑΘΛΗΜΑ ΔΡΟΜΟΥ'), (471, 'Κ23 - Κ19')) +
             line(60, (114, '29-30.5.2027'), (181, 'ΤΟΠΙΚΑ ΠΡΩΤΑΘΛΗΜΑΤΑ ΔΡΟΜΟΥ ΑΤ.Χ/ΑΝΤΟΧΗΣ'), (439, 'ΕΛΙΤ Α/Γ - K19 - ΜΑΣΤΕΡ Α/Γ')) +
             line(80, (114, '25-27.6.2027'), (181, 'ΠΑΝΕΛΛΗΝΙΟ ΠΡΩΤΑΘΛΗΜΑ ΔΡΟΜΟΥ'), (448, 'ΕΛΙΤ Α/Γ - ΜΑΣΤΕΡ Α/Γ')) +
             line(100, (114, '30.4-2.5.2027'), (181, 'ΠΑΝΕΛΛΗΝΙΟ ΠΡΩΤΑΘΛΗΜΑ ΠΙΣΤΑΣ'), (448, 'Κ19 - Κ17'))]
    HEADER = [Word(x, 60, x + 6, 80, text) for x, text in (
        (104, 'ΚΛΑΔΟΣ'), (150, 'ΑΓΩΝΙΣΜΑ'), (280, 'ΟΝΟΜΑΣΙΑ'), (434, 'ΟΡΓΑΝΩΤΗΣ'), (526, 'ΤΟΠΟΘΕΣΙΑ'), (578, 'ΠΕΡΙΦΕΡΕΙΑ'),
        (600, 'ΚΑΤΗΓΟΡΙΑ'), (644, 'ΕΦΗΒΩΝ'), (655, 'ΝΕΑΝΙΔΩΝ'))]
    FULL = [HEADER +
            line(100, (19, '20/03/2027'), (104, 'ΔΡΜ'), (141, 'Χρονομ.'), (200, '49ος ΓΥΡΟΣ ΘΥΣΙΑΣ ΑΤ.ΧΡΟΝ/ΣΗ'), (421, 'ΠΟ ΠΑΤΡΩΝ'), (520, 'ΑΧΑΙΑ'),
                 (578, 'ΤΠΔ'), (599, 'Ν2'), (619, 'Χ'), (633, 'Χ'), (645, 'Χ'), (656, 'Χ')) +
            line(111, (19, '21/03/2027'), (104, 'CFA'), (138, 'Granfondo'), (240, '1ος ΓΥΡΟΣ ΚΟΡΩΝΗΣ'), (421, 'ΣΠΟΚ'), (480, 'ΜΕΣΣΗΝΙΑ, ΚΟΡΩΝΗ'),
                 (578, 'ΤΠΔ'), (599, 'Ν3'), (619, 'Χ'), (645, 'Χ')) +
            line(116, (19, '21/03/2027'), (104, 'CFA *'), (138, 'HillClimb *'), (240, '17η ΑΝΑΒΑΣΗ ΤΑΫΓΕΤΟΥ *'), (421, 'ΣΠΟΚ'), (480, 'ΜΕΣΣΗΝΙΑ *'),
                 (578, 'ΤΠΔ'), (599, 'Ν3 *'), (619, 'Χ'), (645, 'Χ')) +
            line(127, (19, '22/03/2027'), (104, 'ΜΤΒ'), (147, 'XCC'), (240, 'BIKEEXPERT CUP'), (421, 'ΣΥΦΑ'), (510, 'ΑΤΤΙΚΗ'),
                 (578, 'ΤΠΑ'), (599, 'Ν2'), (645, 'Χ'))]

    def test_the_page_names_the_newest_document_of_the_season(self):
        reader = ft.EOP()
        body = ('<a href="/wp-content/uploads/2026/09/ΑΓΩΝΙΣΤΙΚΟ-ΠΡΟΓΡΑΜΜΑ-ΕΟΠ-2026-3.0.pdf">2026</a>'
                '<a href="/wp-content/uploads/2026/12/ΑΓΩΝΙΣΤΙΚΟ-ΠΡΟΓΡΑΜΜΑ-2027-2.2.pdf">2027</a>')
        self.assertEqual(reader.parse(body, reader.PAGE),
                         ([], ['https://hellenic-cycling.gr/wp-content/uploads/2026/12/ΑΓΩΝΙΣΤΙΚΟ-ΠΡΟΓΡΑΜΜΑ-2027-2.2.pdf']))
        self.assertEqual(ft.EOP().parse('<p>Σύντομα</p>', reader.PAGE), ([], []))
        self.assertEqual(ft.EOP().empty_season(), {'unpublished': True, 'review': []})

    def test_the_short_calendar_names_its_categories(self):
        got = ft.EOP().parse_words(self.SHORT)
        self.assertEqual([(e['date'], e['enddate'], e['road'], sorted(e['sexes'])) for e in got], [
            ('2027-03-28', '2027-03-28', True, ['U19M', 'U19W']), ('2027-04-23', '2027-04-25', True, ['U19M', 'U19W']),
            ('2027-05-29', '2027-05-30', True, ['U19M', 'U19W']), ('2027-06-25', '2027-06-27', True, []),
            ('2027-04-30', '2027-05-02', False, ['U19M', 'U19W'])])
        self.assertEqual(got[1]['name'], 'ΠΑΝΕΛΛΗΝΙΟ ΠΡΩΤΑΘΛΗΜΑ ΔΡΟΜΟΥ')

    def test_the_full_calendar_marks_its_categories(self):
        got = ft.EOP().parse_words(self.FULL)
        self.assertEqual([(e['date'], e['name'], e['road'], sorted(e['sexes']), e['place'], e['category'], e.get('kind')) for e in got], [
            ('2027-03-20', '49ος ΓΥΡΟΣ ΘΥΣΙΑΣ ΑΤ.ΧΡΟΝ/ΣΗ', True, ['U19M', 'U19W'], 'ΑΧΑΙΑ', 'Ν2', 'Time trial'),
            ('2027-03-21', '1ος ΓΥΡΟΣ ΚΟΡΩΝΗΣ', True, ['U19M'], 'ΜΕΣΣΗΝΙΑ, ΚΟΡΩΝΗ', 'Ν3', None),
            ('2027-03-21', '17η ΑΝΑΒΑΣΗ ΤΑΫΓΕΤΟΥ', True, ['U19M'], 'ΜΕΣΣΗΝΙΑ', 'Ν3', None),
            ('2027-03-22', 'BIKEEXPERT CUP', False, ['U19M'], 'ΑΤΤΙΚΗ', 'Ν2', None)])

    def test_races_continue_and_the_championship_is_one_event(self):
        old = [race('GR-1', '48ος ΓΥΡΟΣ ΘΥΣΙΑΣ (ΠΑΤΡΑ-ΚΑΛΑΒΡΥΤΑ) ΑΝΑΠΤΥΞΙΑΚΟΣ', '2026-03-22', 'GR', 'M'),
               race('GR-2', '48ος ΓΥΡΟΣ ΘΥΣΙΑΣ ΑΤ.ΧΡΟΝ/ΣΗ', '2026-03-21', 'GR', 'M')]
        out = run(ft.EOP(), ft.EOP().parse_words(self.SHORT), old)
        got = {(r['name'], r['sex']): r for r in published(out)}
        self.assertEqual(got[('49ος ΓΥΡΟΣ ΘΥΣΙΑΣ (ΑΝΑΠΤΥΞΙΑΚΟΣ)', 'M')]['source2026Id'], 'GR-1')
        championship = got[('ΠΑΝΕΛΛΗΝΙΟ ΠΡΩΤΑΘΛΗΜΑ ΔΡΟΜΟΥ', 'U19W')]
        self.assertEqual((championship['type'], championship['place'], championship['country']), ('Road race', '', 'Grčija'))
        self.assertIn('day of the junior race is not published yet', championship['status'])
        # One row for every region's championship is not one race.
        self.assertEqual({u['reason'] for u in out['unmatched']}, {nc.SEVERAL_RACES})
        # The later, longer name of the championship is the same event.
        self.assertEqual(nc.race_key('GR', 'ΠΑΝΕΛΛΗΝΙΟ ΠΡΩΤΑΘΛΗΜΑ ΔΡΟΜΟΥ ΑΤΟΜΙΚΗ ΧΡΟΝΟΜΕΤΡΗΣΗ και ΑΝΤΟΧΗ'), nc.race_key('GR', championship['name']))


class Cyprus(unittest.TestCase):
    ROWS = (('21/2/2027', 'ΑΝΑΒΑΣΗ ΣΤΑΥΡΟΒΟΥΝΙΟΥ', 'Road ITT', 'Road Cup #1', 'Stavrovouni'), ('6/3/2027', 'Academy', 'MTB', 'Academy #1', 'Troodos'),
            ('10/4/2027', 'SPILIA INTERNATIONAL ITT RACE (UCI 1.2)', 'Road ITT', 'Road Cup #3', 'https://www.strava.com/routes/35'),
            ('9/5/2027', 'KORNOS CIRCUIT', 'Road Race', 'Road Cup #4', 'Kornos'), ('27/6/2027', 'Cyprus Championships RR', 'Road Race', 'National Champs', 'Nicosia'),
            ('4/7/2027', 'Cyprus Championships U23', 'Road Race', 'National Champs U23', 'Nicosia'), ('26/9/2027', 'AEL', 'Road ITT', 'Road Cup #5', 'Limassol district'))

    def entries(self):
        words = [w for i, (day, name, kind, series, place) in enumerate(self.ROWS)
                 for w in line(20 + 20 * i, (51, day), (115, name), (325, kind), (380, series), (491, place))]
        return ft.CCF().parse_words([words])

    def test_road_cup_and_championships_have_juniors(self):
        got = [(e['date'], e['name'], bool(e['sexes']), e['uci'], e['place'], e['kind']) for e in self.entries()]
        self.assertEqual(got, [
            ('2027-02-21', 'ΑΝΑΒΑΣΗ ΣΤΑΥΡΟΒΟΥΝΙΟΥ', True, False, 'Stavrovouni', 'Time trial'),
            ('2027-04-10', 'SPILIA INTERNATIONAL ITT RACE (UCI 1.2)', True, True, '', 'Time trial'),
            ('2027-05-09', 'KORNOS CIRCUIT', True, False, 'Kornos', 'Road race'),
            ('2027-06-27', 'Cyprus Championships RR', True, False, 'Nicosia', 'Road race'),
            ('2027-07-04', 'Cyprus Championships U23', False, False, 'Nicosia', 'Road race'),
            ('2027-09-26', 'AEL Road ITT (Road Cup #5)', True, False, 'Limassol district', 'Time trial')])

    def test_renamed_races_keep_their_history(self):
        old = [race('CY-1', 'Stavrovouni Road ITT Race', '2026-02-15', 'CY', 'M'), race('CY-2', 'Kornos Circuit Road Race', '2026-05-10', 'CY', 'M')]
        out = run(ft.CCF(), self.entries(), old)
        self.assertEqual({r['source2026Id'] for r in published(out) if r['sex'] == 'M'}, {'CY-1', 'CY-2'})
        ael = next(r for r in published(out) if r['name'].startswith('AEL') and r['sex'] == 'U19M')
        self.assertEqual((ael['type'], ael['country']), ('Time trial', 'Ciper'))
        again = run(ft.CCF(), self.entries(), old + published(out))
        self.assertEqual((again['newEditions'], again['review']), ([], []))


def lt_row(month, days, discipline, group, name, place):
    return '<tr>\n' + ''.join(f'<td class="x">\n\t{v}\t</td>' for v in ('2027', month, days, discipline, group, name, place, 'Klubas')) + '</tr>'


class Lithuania(unittest.TestCase):
    def test_age_groups_ranges_and_races_abroad(self):
        got, more = ft.LDSF().parse('<table>' + ''.join((
            lt_row('Gegužė', '08', 'PLENTAS', 'Visos', 'Grand Prix Kačerginė ', 'Kaunas'),
            lt_row('Gegužė', '09', 'PLENTAS', 'Visos', 'Labdaros važiavimas', 'Kaunas'),
            lt_row('Birželis', '19-20', 'PLENTAS', 'Elitas/Jauniai', 'Lietuvos čempionatas (KONKRETI DATA BUS PATIKSLINTA)', 'Alytus'),
            lt_row('Birželis', '29-01', 'PLENTAS', 'Jauniai', 'Baltic cup', 'Skuodas'),
            lt_row('Liepa', '03', 'PLENTAS', 'Jauniai', 'Baltic cup II', 'Valmiera, LATVIJA'),
            lt_row('Liepa', '04', 'BMX', 'Visos', 'BMX taurė', 'Vilnius'))) + '</table>', ft.LDSF.PAGE)
        self.assertEqual(more, [])
        self.assertEqual([(e['date'], e['enddate'], e['road'], sorted(e['sexes']), e['pending']) for e in got], [
            ('2027-05-08', '2027-05-08', True, ['U19M', 'U19W'], False), ('2027-05-09', '2027-05-09', True, [], False),
            ('2027-06-19', '2027-06-20', True, ['U19M', 'U19W'], True), ('2027-06-29', '2027-07-01', True, ['U19M', 'U19W'], False),
            ('2027-07-03', '2027-07-03', False, ['U19M', 'U19W'], False), ('2027-07-04', '2027-07-04', False, ['U19M', 'U19W'], False)])

    def test_open_and_junior_races(self):
        entries, _ = ft.LDSF().parse(lt_row('Gegužė', '08', 'PLENTAS', 'Visos', 'Grand Prix Kačerginė', 'Kaunas') +
                                     lt_row('Birželis', '20', 'PLENTAS', 'Jauniai', 'Baltic cup', 'Skuodas'), ft.LDSF.PAGE)
        out = run(ft.LDSF(), entries, [race('LT-1', 'Lidl Grand Prix Kačerginė', '2026-05-09', 'LT', 'M')])
        got = {(r['name'], r['sex']): r for r in published(out)}
        self.assertEqual((got[('Grand Prix Kačerginė', 'M')]['source2026Id'], got[('Grand Prix Kačerginė', 'M')]['openRace']), ('LT-1', 1))
        self.assertNotIn('openRace', got[('Baltic cup', 'U19M')])
        # "Jauniai" does not say that women race too.
        self.assertNotIn(('Baltic cup', 'U19W'), got)


class Luxembourg(unittest.TestCase):
    def tabs(self, *names):
        return ''.join('items.push({name: "%s", pageUrl: "https:\\/\\/docs.google.com\\/spreadsheets\\/d\\/1Aqqx2QcVVR0ryKnYm3oJEhq8ul2-9UZTNX_l-xoCJHI'
                       '\\/pubhtml\\/sheet?headers\\x3dfalse&gid=%d", gid: "%d"});' % (name, i, i) for i, name in enumerate(names))

    def test_the_road_tab_of_the_season(self):
        reader = ft.FSCL()
        self.assertEqual(reader.parse(self.tabs('Calendrier 2026', 'Route 2026'), reader.SHEET), ([], []))
        self.assertEqual(reader.empty_season(), {'unpublished': True, 'review': []})
        self.assertEqual(reader.parse(self.tabs('Route 2026', 'Route 2027'), reader.SHEET), ([], [reader.SHEET + '/sheet?headers=false&gid=1']))

    def test_rows_and_names(self):
        cells = lambda *v: '<tr><th>1</th>' + ''.join(f'<td class="s0">{x}</td>' for x in v) + '</tr>'
        rows = (cells('D_DEBUT', 'D_FIN', 'CLUB', 'NOM', 'CAT_COUR', 'CAT_EPR') +
                cells('dim., 13.06.2027', '', 'CT ATERTDAUL', 'Gp Kropemann', 'JUNIORS', 'ROUTE') +
                cells('jeu., 24.06.2027', '', 'FSCL', 'Championnats Nationaux CLM', 'JUNIORS / ELITES', 'ROUTE') +
                cells('dim., 05.09.2027', '', 'X', 'Bike Day', 'LOISIR', 'VTT'))
        entries, _ = ft.FSCL().parse(rows, 'tab')
        self.assertEqual([(e['date'], e['road'], sorted(e['sexes'])) for e in entries], [
            ('2027-06-13', True, ['U19M']), ('2027-06-24', True, ['U19M']), ('2027-09-05', False, [])])
        old = [race('LU-1', 'GP Kropemann – Juniors/Espoirs/Elites', '2026-06-14', 'LU', 'M'),
               race('LU-2', 'Championnats Nationaux Luxembourg – CLM', '2026-06-25', 'LU', 'M')]
        self.assertEqual([r['source2026Id'] for r in published(run(ft.FSCL(), entries, old))], ['LU-1', 'LU-2'])


class MovedRaces(unittest.TestCase):
    SEVILLA = 'VUELTA CICLISTA A SEVILLA - CHALLENGE GP LHOIST ESTEPA'

    def test_a_published_race_follows_its_number_to_any_date(self):
        old = race('confirmed-2027-93c7cea80c30a4411f66', self.SEVILLA, '2027-03-13', 'ES', 'M', enddate='2027-03-14', officialEventId='ES-RFEC-36071')
        days = [rfec_entry(self.SEVILLA + ' DIA 1', '2027-05-01', eid='36071'), rfec_entry(self.SEVILLA + ' DIA 2', '2027-05-02', eid='36072')]
        out = run(nc.RFEC(), days, [old])
        self.assertEqual([(p['raceId'], p['fields']) for p in out['proposed']], [(old['id'], {'date': '2027-05-01', 'enddate': '2027-05-02'})])
        self.assertEqual((out['newEditions'], out['review'], out['unmatched']), ([], [], []))
        # The number alone, or a number given by hand to a PDF's row, does not move a race.
        self.assertIsNone(nc.same_event_id(nc.RFEC(), {**days[0], 'name': 'TROFEO VALLADOLID'}, 'U19M', [old]))
        self.assertIsNone(nc.same_event_id(nc.RFEC(), {**days[0], 'eventId': 'pdf2027-001'}, 'U19M', [{**old, 'officialEventId': 'ES-RFEC-pdf2027-001'}]))

    def test_an_earlier_race_far_from_its_date(self):
        old = race('ES-1', 'XXIX MEMORIAL SAMUEL LLORCA', '2026-05-03', 'ES', 'M', place='DENIA')
        entry = rfec_entry('XXX MEMORIAL SAMUEL LLORCA', '2027-02-21', place='PEGO')
        [new] = published(run(nc.RFEC(), [entry], [old]))
        self.assertEqual((new['source2026Id'], new['date'], new['place']), ('ES-1', '2027-02-21', 'PEGO'))
        for entries, races in (([entry, rfec_entry('XXX MEMORIAL SAMUEL LLORCA', '2027-10-10', eid='2')], [old]),  # two dates
                               ([entry], [old, {**old, 'id': 'ES-2', 'date': '2026-09-20', 'enddate': '2026-09-20'}])):  # two earlier races
            out = run(nc.RFEC(), entries, races)
            self.assertNotIn('ES-1', {r['source2026Id'] for r in published(out) if r['date'] == '2027-02-21'})


class OneNameSeveralRaces(unittest.TestCase):
    NAME = 'CHALLENGE VOLTA A LA COMUNITAT VALENCIANA'

    def rounds(self, *rows):
        return [rfec_entry(self.NAME, date, eid=eid, place=place) for eid, date, place in rows]

    def test_a_series_is_one_race_per_town(self):
        rounds = self.rounds(('1', '2027-02-13', 'PEGO'), ('2', '2027-03-13', 'ROTOVA'))
        first = published(run(nc.RFEC(), rounds, []))
        self.assertEqual([r['name'] for r in first], [self.NAME + ' – PEGO', self.NAME + ' – ROTOVA'])
        self.assertEqual(len({r['id'] for r in first}), 2)
        # The next day nothing is added; a round added later is its own race.
        later = rounds + self.rounds(('3', '2027-04-17', 'BELLREGUARD'))
        self.assertEqual([r['name'] for r in published(run(nc.RFEC(), later, first))], [self.NAME + ' – BELLREGUARD'])
        # A round that moves keeps its number, the others stay.
        moved = self.rounds(('1', '2027-02-13', 'PEGO'), ('2', '2027-05-08', 'ROTOVA'))
        out = run(nc.RFEC(), moved, first)
        self.assertEqual([(p['raceId'], p['fields']['date']) for p in out['proposed']], [(first[1]['id'], '2027-05-08')])
        self.assertEqual(out['newEditions'], [])

    def test_two_dates_do_not_share_one_edition(self):
        old = race('ES-1', self.NAME, '2026-03-14', 'ES', 'M', place='PEGO')
        rounds = self.rounds(('1', '2027-03-13', 'PEGO'), ('2', '2027-03-27', 'ROTOVA'))
        first = published(run(nc.RFEC(), rounds, [old]))
        self.assertEqual(len({r['id'] for r in first}), 2)
        self.assertEqual([(r['source2026Id'], r['date']) for r in first], [('ES-1', '2027-03-13'), ('', '2027-03-27')])

    def test_weekly_races_in_one_town_stay_for_a_person(self):
        out = run(nc.RFEC(), self.rounds(('1', '2027-04-06', 'MÖHLIN'), ('2', '2027-04-13', 'MÖHLIN')), [])
        self.assertEqual((out['newEditions'], {u['reason'] for u in out['unmatched']}), ([], {nc.SHARED_NAME}))

    def test_a_name_with_cadets_and_juniors_is_a_junior_race(self):
        self.assertFalse(nc.not_u19('VUELTA CICLISTA A EXTREMADURA CADETE Y JUNIOR FEMENINA'))
        self.assertFalse(nc.not_u19('Omloop van de Houtse Linies nieuwelingen en junioren — Junioren (M)'))
        # What is added is not tidied away again on the same run.
        entry = rfec_entry('VUELTA CICLISTA A EXTREMADURA CADETE Y JUNIOR FEMENINA', '2027-04-23', category='6.6. · Cadete Fem., Junior Fem.', sexes=('U19W',))
        [new] = published(run(nc.RFEC(), [entry], []))
        confirmed = {new['id']: new}
        self.assertEqual((new['openRace'], nc.tidy_new_races(confirmed, NOW, {'changes': []}), list(confirmed)), (2, [], [new['id']]))
        for name in ('TROFEO CADETES SANT ONOFRE', 'COPA MASTER JUNIOR', 'BK TIJDRIJDEN MEISJES U17'):
            self.assertTrue(nc.not_u19(name), name)


class CancelledRaces(unittest.TestCase):
    RID = 'confirmed-2027-aa'

    def setUp(self):
        self.race = race(self.RID, 'TROFEO GUERRITA', '2027-05-01', 'ES', 'M', officialEventId='ES-RFEC-7', state='active')
        self.live = rfec_entry('TROFEO GUERRITA', '2027-05-01', eid='7')
        self.off = {**self.live, 'cancelled': True}

    def apply(self, out, overlay, by_id, history=None):
        return cc.apply_cancellations(overlay, by_id, out['cancelled'], out['listed'], NOW, history or {'changes': []})

    def test_cancelled_then_listed_again(self):
        overlay, history = {'races': {self.RID: {'fields': {'place': 'ALCANTARILLA'}, 'updatedAt': 'x', 'sourceUrl': 'https://a', 'adapter': 'b'}}}, {'changes': []}
        out = run(nc.RFEC(), [self.off], [self.race])
        self.assertEqual(self.apply(out, overlay, {self.RID: self.race}, history), ([self.RID], [], []))
        record = overlay['races'][self.RID]
        self.assertEqual((record['fields'], record['adapter']), ({'place': 'ALCANTARILLA', 'state': 'cancelled'}, nc.RFEC.adapter))
        self.assertEqual(history['changes'][-1]['after'], {'state': 'cancelled'})
        off = {**self.race, 'state': 'cancelled'}
        self.assertEqual(self.apply(run(nc.RFEC(), [self.off], [off]), overlay, {self.RID: off}, history), ([], [], []))
        self.assertEqual(self.apply(run(nc.RFEC(), [self.live], [off]), overlay, {self.RID: off}, history), ([], [self.RID], []))
        self.assertEqual(overlay['races'][self.RID]['fields'], {'place': 'ALCANTARILLA'})
        digest, noteworthy = notify.build_digest({'startedAt': NOW}, history)
        self.assertTrue(noteworthy)
        self.assertIn(f'{self.RID}): cancelled', digest)
        self.assertIn(f'{self.RID}): no longer cancelled', digest)

    def test_an_organisers_cancellation_is_not_undone(self):
        overlay = {'races': {self.RID: {'fields': {'state': 'cancelled'}, 'updatedAt': 'x', 'sourceUrl': 'https://a', 'adapter': 'schema-event-v1'}}}
        out = run(nc.RFEC(), [self.live], [{**self.race, 'state': 'cancelled'}])
        self.assertEqual(self.apply(out, overlay, {self.RID: {**self.race, 'state': 'cancelled'}}), ([], [], []))
        self.assertIn(self.RID, overlay['races'])

    def test_only_the_calendars_own_number_cancels_and_doubt_goes_to_a_person(self):
        overlay = {'races': {}}
        self.assertEqual(run(nc.RFEC(), [{**self.off, 'eventId': '8'}], [self.race])['cancelled'], [])
        both = nc.plan({r.name: {'reader': r, 'entries': [e], 'pages': 1, 'errors': []} for r, e in
                        ((nc.RFEC(), self.off), (next(r for r in nc.READERS if r.name == 'FCRM'), self.live))}, [self.race], NOW, edition)
        marked, _, review = self.apply(both, overlay, {self.RID: self.race})
        self.assertEqual((marked, [r['category'] for r in review], overlay), ([], ['maybe_cancelled'], {'races': {}}))
        uci = {**self.race, 'id': 'uci-2027-1'}
        marked, _, review = cc.apply_cancellations(overlay, {'uci-2027-1': uci}, [{'raceId': 'uci-2027-1', 'sourceUrl': 'https://a', 'adapter': 'x'}],
                                                   set(), NOW, {'changes': []})
        self.assertEqual((marked, len(review), overlay), ([], 1, {'races': {}}))

    def test_many_cancellations_at_once_change_nothing(self):
        races = {str(i): {**self.race, 'id': str(i)} for i in range(cc.MAX_CANCELLED_PER_READER + 1)}
        overlay = {'races': {}}
        marked, _, review = cc.apply_cancellations(overlay, races, [{'raceId': i, 'sourceUrl': 'https://a', 'adapter': 'x'} for i in races],
                                                   set(), NOW, {'changes': []})
        self.assertEqual((marked, overlay['races'], [r['category'] for r in review]), ([], {}, ['safety_circuit_breaker']))


class WithdrawnRaces(unittest.TestCase):
    def published(self, n, date='2027-05-01'):
        return race(f'confirmed-2027-{n}', f'TROFEO NUMERO {n}', date, 'ES', 'M', officialEventId=f'ES-RFEC-{n}', sourceUrl='https://rfec.com/x')

    def test_a_race_the_calendar_no_longer_lists(self):
        other = rfec_entry('OTRA CARRERA', '2027-06-01', eid='99')
        gone = [self.published(1), self.published(2, '2026-12-01'), {**self.published(3), 'state': 'cancelled'}]
        review = run(nc.RFEC(), [other], gone)['review']
        self.assertEqual([(r['category'], r['raceId']) for r in review], [('maybe_cancelled', 'confirmed-2027-1')])
        # Still listed (a new number, the same name), or a calendar that could not be read completely.
        self.assertEqual(run(nc.RFEC(), [other, rfec_entry('TROFEO NUMERO 1', '2027-05-01', eid='5')], gone)['review'], [])
        self.assertEqual(run(nc.RFEC(), [other], gone, errors=['https://rfec.com/x'])['review'], [])

    def test_many_missing_races_are_one_item(self):
        other = rfec_entry('OTRA CARRERA', '2027-06-01', eid='99')
        review = run(nc.RFEC(), [other], [self.published(n) for n in range(1, 9)])['review']
        self.assertEqual([r['category'] for r in review], ['unsupported_or_changed'])


class SettledFFCPages(unittest.TestCase):
    URL = 'https://competitions.ffc.fr/calendrier/competition/2027/5064347001/boucles-de-lessor/'
    EXCLUDED = {'eventId': '5064347001', 'name': "BOUCLES DE L'ESSOR", 'date': '2027-01-30', 'enddate': '2027-01-30'}

    def test_only_a_clear_other_class_is_settled(self):
        record = {'status': 'ok', 'readerVersion': 11, 'ffcNonJunior': self.EXCLUDED, 'targetYearEvidence': True, 'needsReview': False, 'reviewReasons': []}
        self.assertTrue(scheduling.is_settled(record, 11))
        for change in ({'status': 'error'}, {'readerVersion': 10}, {'ffcNonJunior': None}, {'needsReview': True},
                       {'ffcDetail': {'id': 1}}, {'observations': {'a': 1}}):
            self.assertFalse(scheduling.is_settled({**record, **change}, 11), change)
        self.assertFalse(scheduling.is_settled(None, 11))

    def test_a_changed_calendar_entry_is_read_today(self):
        entry = {'sourceUrl': self.URL, 'eventId': '5064347001', 'name': "Boucles de l'Essor"}
        calendar = {'ffcCalendarEntries': [entry], 'calendarDateEvidence': {self.URL: [['2027-01-30', '2027-01-30']]}}
        changed = lambda **change: scheduling.settled_entry_changed({**calendar, **change}, self.URL, self.EXCLUDED)
        self.assertFalse(changed())
        self.assertTrue(changed(ffcCalendarEntries=[{**entry, 'name': "Boucles de l'Essor U19"}]))
        self.assertTrue(changed(ffcCalendarEntries=[{**entry, 'eventId': '1'}]))
        self.assertTrue(changed(calendarDateEvidence={self.URL: [['2027-02-06', '2027-02-06']]}))


class CoveredPages(unittest.TestCase):
    def test_pages_whose_content_is_already_known(self):
        self.assertEqual(nc.covered('https://www.federciclismo.it/ricerca-gare/dettaglio-gara/?raceid=183189&site=ciclocross_it'), 'FCI')
        self.assertIsNone(nc.covered('https://www.federciclismo.it/ricerca-gare/dettaglio-gara/?raceid=183189&site=strada_it'))
        self.assertEqual(nc.covered(ft.FSCL.SHEET + '/sheet?headers=false&gid=855842724'), 'FSCL')
        reader = next(r for r in nc.READERS if r.name == 'Baden-Württemberg')
        self.assertEqual(nc.covered(reader.transcription()['pdfUrl']), reader.name)
        self.assertIsNone(nc.covered('https://wrsv.de/fileadmin/wrsv/another.pdf'))
        self.assertEqual(nc.covered(ft.EOP.PAGE), 'EOP')


if __name__ == '__main__':
    unittest.main()
