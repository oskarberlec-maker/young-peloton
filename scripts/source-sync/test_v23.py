"""V23: the Swedish cup (SWE Cup) and the calendar of the Walloon federation (FCWB)."""
import pinned_season  # noqa: F401  (first: sets the season)
import unittest
from urllib.error import HTTPError

import federation_lists as fl
import national_calendars as nc
from test_national_calendars import race as a_race
from test_v20 import published, run

SWE, FCWB = fl.FEDERATION_LISTS


def cup(*rows, year=2027):
    return (f'<h1>SWE Cup landsväg {year}</h1><time>{year - 1}-11-10 | 17:49</time><h3>SWE Cup landsväg {year}</h3><p>' + '<br />\n'.join(rows)
            + '</p><p>Vi återkommer med mer info!</p></article><h2>Mer</h2><p><strong>1 maj:</strong> En annan nyhet.</p>')


CUP = cup('<strong>24 april:</strong> Kinnekulle.', '<strong>16 maj:</strong> Lyngbyloppet.', '<strong>29 maj:</strong> Markimloppet Vallentuna.',
          '<strong>5 juni:</strong> Uppsala.', '<strong>6 juni:</strong> Falun.', '<strong>27–29 augusti</strong>: Svanesund.')


def swedish(number, name, date, **extra):
    """Every round of 2026 is stored once per start group."""
    return [a_race(f'SE-SWE-{number}-{group}', f'SWE Cup – {name}', date, 'SE', sex, **extra)
            for group, sex in (('HerrarB', 'M'), ('HerrarC', 'M'), ('DamerA', 'Ž'), ('DamerB', 'Ž'))]


class Sweden(unittest.TestCase):
    def test_dates_and_places(self):
        entries = SWE.parse(CUP, SWE.PAGE)[0]
        self.assertEqual([(e['eventId'], e['name'], e['date'], e['enddate'], e['place']) for e in entries], [
            ('2027-kinnekulle', 'SWE Cup – Kinnekulle', '2027-04-24', '2027-04-24', 'Kinnekulle'),
            ('2027-lyngbyloppet', 'SWE Cup – Lyngbyloppet', '2027-05-16', '2027-05-16', ''),
            ('2027-vallentuna', 'SWE Cup – Markimloppet Vallentuna', '2027-05-29', '2027-05-29', ''),
            ('2027-uppsala', 'SWE Cup – Uppsala', '2027-06-05', '2027-06-05', 'Uppsala'),
            ('2027-falun', 'SWE Cup – Falun', '2027-06-06', '2027-06-06', 'Falun'),
            ('2027-svanesund', 'SWE Cup – Svanesund', '2027-08-27', '2027-08-29', 'Svanesund')])

    def test_the_layout_of_the_running_season(self):
        rows = ('<li><strong>SWE Cup Landsväg #2</strong>: Jönköping, 25 april<br /><a href="/event/1"><em>Resultat.</em></a></li>'
                '<li><strong>SWE Cup Landsväg #3</strong>: Lyngbyloppet 16maj<br /></li>'
                '<li><strong>SWE Cup Landsväg #6:</strong> Svanesunds 3-dagars, 30 juli–1 augusti<br /></li><li>Damer A: 90–120km</li>')
        entries = SWE.parse(cup(rows), SWE.PAGE)[0]
        self.assertEqual([(e['eventId'], e['date'], e['enddate']) for e in entries],
                         [('2027-jonkoping', '2027-04-25', '2027-04-25'), ('2027-lyngbyloppet', '2027-05-16', '2027-05-16'),
                          ('2027-svanesund', '2027-07-30', '2027-08-01')])
        entries = SWE.parse(cup('<strong>30 juli–1 augusti:</strong> Svanesund.'), SWE.PAGE)[0]
        self.assertEqual([(e['date'], e['enddate']) for e in entries], [('2027-07-30', '2027-08-01')])

    def test_every_round_is_an_open_race_that_continues_last_year(self):
        known = (swedish(17210, 'Kinnekulle Energi-loppet', '2026-04-25') + swedish(18407, 'Nationaldagsloppet', '2026-06-06', place='Vallentuna')
                 + swedish(18468, 'ByggPartnerloppet', '2026-07-26', place='Falun')
                 + swedish(17603, 'Svanesunds 3-dagars', '2026-08-28', enddate='2026-08-30', type='Etapna dirka'))
        entries = SWE.parse(CUP, SWE.PAGE)[0]
        out = published(run(SWE, entries, known))
        found = {(r['name'], r['sex']): r for r in out}
        self.assertEqual(len(out), 12)
        self.assertTrue(all(r['openRace'] == 1 and 'juniors race together' in r['status'] for r in out))
        for name, sex, original in (('Kinnekulle', 'M', 'SE-SWE-17210-HerrarB'), ('Kinnekulle', 'Ž', 'SE-SWE-17210-DamerA'),
                                    ('Markimloppet Vallentuna', 'M', 'SE-SWE-18407-HerrarB'), ('Falun', 'Ž', 'SE-SWE-18468-DamerA'),
                                    ('Svanesund', 'M', 'SE-SWE-17603-HerrarB'), ('Uppsala', 'U19W', '')):
            self.assertEqual(found['SWE Cup – ' + name, sex]['source2026Id'], original)
        self.assertEqual(found['SWE Cup – Uppsala', 'U19M']['country'], 'Švedska')
        again = run(SWE, SWE.parse(CUP, SWE.PAGE)[0], known + out)
        self.assertEqual((published(again), again['review'], again['proposed']), ([], [], []))

    def test_season_not_announced_yet(self):
        class Missing:
            code = 404

            def get(self, url, previous):
                raise HTTPError(url, self.code, 'Not Found', {}, None)
        fetcher = Missing()
        results, review = nc.read_calendars(fetcher, (SWE,))
        self.assertEqual((results['SWE Cup']['unpublished'], results['SWE Cup']['errors'], review), (True, [], []))
        fetcher.code = 403
        results, review = nc.read_calendars(fetcher, (SWE,))
        self.assertEqual((results['SWE Cup']['unpublished'], len(review)), (False, 1))

    def test_a_changed_page_is_an_error(self):
        self.assertEqual(SWE.parse(cup('Datum kommer.'), SWE.PAGE)[0], [])
        for page in (cup('<strong>24 april</strong> Kinnekulle', '25 april, Jönköping'), cup('<strong>31 april:</strong> Kinnekulle.'), cup(year=2026)):
            with self.assertRaises(ValueError):
                SWE.parse(page, SWE.PAGE)


def row(number, date, place, label, name):
    return (f'<tr class="ListeCourse"><td><i class="fa fa-calendar"></i> {date} | <i class="fa fa-map-marker"></i> {place} | '
            f'<i class="fa fa-bookmark-o"></i> {label}</br><span class="TitreCourse">{name}</span></td><td style="width: 50px;">'
            f'<a href="/page3.asp?ClubID=563&LG=FR&PageGroupeID=54&action=Details&CourseID={number}"><i class="fa"></i></a></td></tr>')


def calendar(*rows, selected=' selected'):
    return (f"<select name='DisciplineOrganisation'><option>Piste</option>\n<option{selected}>Route</option></select>"
            f'<table class="table">{"".join(rows)}</table>')


class Wallonia(unittest.TestCase):
    def entries(self, *rows):
        return FCWB.parse(calendar(*(row(*r) for r in rows)), FCWB.PAGE)[0]

    def test_classes(self):
        for label, name, fields in (
                ('U19', 'Grand Prix', {'U19M': 'junior'}), ('MJ 1.1 - U19', 'Classic', {'U19M': 'junior'}),
                ('U17 - U19', 'Grand Prix', {'U19M': 'youth'}), ('U12 - U17 - U19 - Elites 3 - Masters - Dames', 'Challenge', {'U19M': 'open'}),
                ('1.16 IC YWCS', 'LIEGE-BASTOGNE-LIEGE DAMES JUNIORS', {'U19W': 'junior'}), ('1.16 Top Compétition', 'Course de Côte', {'U19W': 'known'}),
                ('Dames Jeunesse 1.16 (Championnat FCWB&', 'Championnat', {'U19W': 'youth'}), ('Dames 1.15', 'Grand Prix', {}), ('U17', 'Grand Prix', {}),
                ('U12 - U15', "Kid's Race", {}), ('Elites 2 &amp; U23', 'Flèche', {}), ('Toutes catégories', 'Gravel', {}), ('ME 1.1', 'Classic', {})):
            with self.subTest(label):
                self.assertEqual(self.entries((1, '01/05/2027', 'HARCHIES', label, name))[0]['fields'], fields)

    def test_rows(self):
        entries = self.entries((7631, '23/05/2027', 'BELOEIL', 'U19', 'Grand Prix Easy Services Electricit&eacute;'),
                               (7833, '24/07/2027', 'WANNE (TROIS-PONTS)', 'U19', 'Pas de nom pour cette épreuve'),
                               (7770, '26/06/2027', "Annulé! - MONT DE L'ENCLUS", 'U19', 'Annulé! - 7e GP Sélection Meubles'),
                               (7771, '27/06/2027', 'REPORTE - ATH', 'U19', 'Grand Prix'), (6562, '08/05/2027', '', 'MJ 1.1 - U19', 'L-B-L JUNIORS'))
        self.assertEqual([(e['name'], e['place'], e['date'], e['cancelled'], e['pending'], e['uci']) for e in entries], [
            ('Grand Prix Easy Services Electricité', 'BELOEIL', '2027-05-23', False, False, False),
            ('WANNE (TROIS-PONTS)', 'WANNE (TROIS-PONTS)', '2027-07-24', False, False, False),
            ('7e GP Sélection Meubles', "MONT DE L'ENCLUS", '2027-06-26', True, False, False),
            ('Grand Prix', 'ATH', '2027-06-27', False, True, False), ('L-B-L JUNIORS', '', '2027-05-08', False, False, True)])
        self.assertEqual(nc.calendar_event_page(entries[0]['sourceUrl']), 'FCWB')
        self.assertEqual(nc.covered(FCWB.PAGE), 'FCWB')

    def test_the_search_form_is_sent_and_a_season_without_races_is_not_an_error(self):
        class Form:
            asked = []

            def get(self, url, previous, data=None):
                self.asked.append((url, data))
                return {'body': calendar().encode('cp1252'), 'finalUrl': url}
        results, review = nc.read_calendars(Form(), (FCWB,))
        self.assertEqual(Form.asked, [(FCWB.PAGE, b'ProvinceEpreuve=&DisciplineOrganisation=Route&DateEpreuve=')])
        self.assertEqual((results['FCWB']['unpublished'], review), (True, []))

    def test_a_changed_page_is_an_error(self):
        for page in (calendar(selected=''), calendar('<tr class="ListeCourse"><td>01/05/2027</td></tr>'),
                     calendar(row(1, '1 mai', 'ATH', 'U19', 'Grand Prix'))):
            with self.assertRaises(ValueError):
                FCWB.parse(page, FCWB.PAGE)

    def test_new_and_continued_races(self):
        known = [a_race('BE-FCWB-6589-M', 'Grand Prix Emile Degueldre', '2026-05-14', 'BE', place='WALHAIN')]
        entries = self.entries((8001, '13/05/2027', 'WALHAIN', 'U19', 'Grand Prix Emile Degueldre'), (8002, '05/06/2027', 'ATH', 'U19', 'Souvenir Dupont'),
                               (8003, '06/07/2027', 'ORCHIMONT', '1.16 Top Compétition', 'Course de Côte Dames'),
                               (8004, '07/07/2027', 'ORCHIMONT', '1.16', 'Youth Women Cycling Series'))
        out = run(FCWB, entries, known)
        self.assertEqual([(r['name'], r['sex'], r['source2026Id'], r['officialEventId'], r.get('openRace')) for r in published(out)], [
            ('Grand Prix Emile Degueldre', 'M', 'BE-FCWB-6589-M', 'BE-FCWB-8001', None), ('Souvenir Dupont', 'U19M', '', 'BE-FCWB-8002', None),
            ('Youth Women Cycling Series', 'U19W', '', 'BE-FCWB-8004', 2)])  # 2: with U17 riders only
        self.assertIn('cadets', published(out)[2]['status'])
        self.assertEqual([u['eventId'] for u in out['unmatched']], ['8003'])


class SameRaceInTwoCalendars(unittest.TestCase):
    def listed(self, name, place, date='2027-09-26', sex='U19M', **extra):
        return a_race('confirmed-2027-x', name, date, 'BE', sex, place=place, **extra)

    def add(self, races, place='JEMEPPE-SUR-MEUSE', label='U19', name='GP BECCO', date='26/09/2027'):
        entries = FCWB.parse(calendar(row(9001, date, place, label, name)), FCWB.PAGE)[0]
        out = run(FCWB, entries, races)
        return len(published(out)), [v['raceId'] for v in out['verified']], len(out['review'])

    def test_the_national_calendar_names_the_town(self):
        same = (0, ['confirmed-2027-x'], 0)
        self.assertEqual(self.add([self.listed('Jemeppe', 'Jemeppe')]), same)
        self.assertEqual(self.add([self.listed('Angreau-Honnelles', 'Angreau')], 'HONNELLES', name='Grand Prix du Haut Pays'), same)
        self.assertEqual(self.add([self.listed('Liège-Bastogne-Liège Junior Women', 'luik', sex='Ž')], '', '1.16', 'LIEGE-BASTOGNE-LIEGE DAMES JUNIORS'), same)

    def test_other_races_stay_apart(self):
        for race in (self.listed('Jemeppe', 'Jemeppe', date='2027-09-25'), self.listed('Jemeppe', 'Jemeppe', sex='U19W'),
                     self.listed('Huy-sur-Meuse', 'Huy')):
            self.assertEqual(self.add([race]), (1, [], 0))
        self.assertEqual(self.add([self.listed('Mont-Saint-Guibert', 'Mont-Saint-Guibert')], "MONT DE L'ENCLUS")[0], 1)

    def test_two_races_of_this_calendar_on_one_day(self):
        rows = [row(1, '05/06/2027', 'LONGLIER', 'U19', 'Journée cycliste Longlier'), row(2, '05/06/2027', 'LANEUVILLE', 'U19', 'Journée cycliste Laneuville')]
        read = lambda: FCWB.parse(calendar(*rows), FCWB.PAGE)[0]  # noqa: E731
        first = published(run(FCWB, read(), []))
        self.assertEqual(len(first), 2)
        again = run(FCWB, read(), first)
        self.assertEqual((published(again), again['review']), ([], []))
        self.assertEqual([(v['raceId'], v['sourceUrl'][-1]) for v in again['verified']], [(first[0]['id'], '1'), (first[1]['id'], '2')])


if __name__ == '__main__':
    unittest.main()
