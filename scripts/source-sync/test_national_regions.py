"""Spanish regional, Swiss, Belgian and Estonian calendars (layouts checked 2026-12-10)."""
import json
import unittest

import national_calendars as nc
from confirmations import edition
from test_national_calendars import NOW, Fetcher, race, rfec_row, RFEC_PAGE

FCCV = nc.SpanishRegion('FCCV', 'fccv.es', 'valenciana')
FCCV_URL = FCCV.seeds()[0]
SWISS = nc.SwissCycling()
SWISS_URL = SWISS.seeds()[0]


def plan(results, races):
    return nc.plan({reader.name: {'reader': reader, 'entries': entries, 'pages': 1, 'errors': []}
                    for reader, entries in results}, races, NOW, edition)


def swiss_row(rid, date, title, cls, groups, place='Sessa TI'):
    abbrs = ', '.join(f"<abbr title='{g}'>X</abbr>" for g in groups)
    return (f'<tr id="id-{rid}" data-race-type=""><td class="text-right" scope="row" data-text="{date}">'
            f'<span>{date}</span></td><td><a href="/de/veranstaltungen/kalender/?race={rid}">{title}</a></td>'
            f'<td>{place}</td><td>Strasse</td><td>{cls}</td><td>{abbrs}</td></tr>')


SWISS_PAGE = ('<table><tbody>'
              + swiss_row(9707, '14.03.2027', 'GP TICINO 2027', 'National', ['U19 Männer', 'Elite Frauen + Frauen FB'])
              + swiss_row(9641, '06.04.2027', 'Dienstag-Abend-Rennen', 'Regional-Training', ['U19 Männer', 'U15'])
              + swiss_row(9570, '27.03.2027', '46. GP Osterhas', 'National', ['U19 Männer + Master', 'U17 Männer'])
              + swiss_row(9609, '29.03.2027', 'GP RSC Aaretal', 'National', ['U19 + U17 Frauen (FB)', 'U17 Männer'])
              + swiss_row(9658, '25.09.2027', 'Swiss Cycling Talentsichtungstag', 'National', ['U19 Männer'])
              + swiss_row(9718, '03.09.2027', '51. GP Rüebliland', 'MJ 2.1', ['U19 Männer'])
              + swiss_row(9001, '03.09.2026', 'Old season', 'National', ['U19 Männer'])
              + '</tbody></table>')

EJL_PAGE = ''.join(
    f'<li><a class="c-competition-item" href="https://ejl.ee/voistlus/{rid}"><div><p><small>{date}</small></p></div>'
    f'<div><span class="badge js-listjs-discipline">{discipline}</span></div>'
    f'<div><h5 class="mb-0 js-listjs-name">{name}</h5><p><small class="js-listjs-category">{category}</small></p></div></a></li>'
    for rid, date, discipline, name, category in (
        (330, '01.05.2027', 'MNT', 'X Otepää GP', '2. kategooria'),
        (334, '06.02.2027', 'MTB', 'Elva Talikross', '3. kategooria'),
        (376, '25.06.2027', 'MNT', 'Eesti meistrivõistlused grupisõidus (M/NJ, M/NU, M/NE)', 'EMV'),
        (341, '29.05.2027', 'MNT', 'EHL Profiles 69. Elva Tänavasõit', '3. kategooria')))


class SpanishRegions(unittest.TestCase):
    def test_regional_page_uses_rfec_layout_and_its_own_links(self):
        page = rfec_row(36245, '18<br>ABR', 'Carretera', '1.14.5', 'IV MEMORIAL SERGIO BAEZA', 'Junior', True).replace(
            'https://rfec.com/', 'https://fccv.es/')
        entries, _ = FCCV.parse('<table>' + page + '</table>', FCCV_URL)
        self.assertEqual(entries[0]['sourceUrl'], 'https://fccv.es/index.php/smartweb/inscripciones/prueba/36245-X')
        self.assertEqual(entries[0]['date'], '2027-04-18')

    def test_a_link_to_another_host_is_not_stored(self):
        page = rfec_row(36697, '18<br>ABR', 'Carretera', '1.14.5', 'X', 'Junior', True).replace('https://rfec.com/', 'https://localhost/')
        self.assertEqual(FCCV.parse('<table>' + page + '</table>', FCCV_URL)[0][0]['sourceUrl'], FCCV_URL)

    def test_only_the_season_page_is_read(self):
        with self.assertRaises(ValueError):
            FCCV.parse(RFEC_PAGE, FCCV_URL.replace('/2027/0/0/0', '/2026'))

    def test_a_season_not_yet_published_is_quiet(self):
        class Redirecting(Fetcher):
            def get(self, url, previous):
                return {'body': b'', 'contentType': 'text/html', 'redirectedHost': True,
                        'finalUrl': 'https://fcciclismo.com/index.php/es/smartweb/seccion/calendario/cantabria/2026'}
        results, review = nc.read_calendars(Redirecting({}), readers=[nc.SpanishRegion('FCC', 'fcciclismo.com', 'cantabria')])
        self.assertEqual((review, results['FCC']['entries'], results['FCC']['unpublished']), ([], [], True))
        self.assertTrue(nc.season_redirect(FCCV_URL, 'https://localhost/index.php/es/smartweb/seccion/calendario/baleares/2026'))
        self.assertFalse(nc.season_redirect(FCCV_URL, 'https://fccv.es/'))
        self.assertFalse(nc.season_redirect(FCCV_URL, 'https://other.example/calendario/2026'))

    def test_same_race_in_national_and_regional_calendar_is_added_once(self):
        def junior(pid):
            return {'eventId': pid, 'name': 'XLI TROFEO X JUNIOR', 'date': '2027-04-10', 'enddate': '2027-04-10', 'road': True,
                    'sexes': {'U19M'}, 'uci': False, 'category': '1.14.5 · Junior', 'place': 'X', 'region': '',
                    'sourceUrl': 'https://rfec.com/x', 'calendarUrl': 'https://rfec.com/c'}
        out = plan([(nc.RFEC(), [junior('36001')]), (FCCV, [junior('36001')])], [])
        self.assertEqual(len(out['newEditions']), 1)
        self.assertEqual(out['newEditions'][0]['newEdition']['officialEventId'], 'ES-RFEC-36001')
        self.assertEqual((out['proposed'], out['review']), ([], []))

    def test_cadet_races_are_not_new_junior_races(self):
        entry = {'eventId': '1', 'name': 'BAZTANDARRA IV. KADETE SARIA', 'date': '2027-06-19', 'enddate': '2027-06-19',
                 'road': True, 'sexes': {'U19W'}, 'uci': False, 'category': '1.14.31 · Junior Fem.', 'place': '',
                 'region': '', 'sourceUrl': 'https://fnciclismo.es/x', 'calendarUrl': 'https://fnciclismo.es/c'}
        self.assertEqual(plan([(nc.SpanishRegion('FNC', 'fnciclismo.es', 'navarra'), [entry])], [])['newEditions'], [])


class Swiss(unittest.TestCase):
    def test_rows_categories_and_new_race_rules(self):
        entries = {e['eventId']: e for e in SWISS.parse(SWISS_PAGE, SWISS_URL)[0]}
        self.assertNotIn('9001', entries)
        ticino = entries['9707']
        self.assertEqual((ticino['date'], ticino['sexes'], ticino['place']), ('2027-03-14', {'U19M'}, 'Sessa'))
        self.assertEqual(ticino['sourceUrl'],
                         'https://www.swiss-cycling.ch/de/veranstaltungen/kalender/?race=9707&discipline=strasse&complete_year=true')
        self.assertEqual(entries['9609']['sexes'], {'U19W'})
        self.assertTrue(entries['9718']['uci'])
        rule = nc.SwissCycling.new_race_class
        self.assertTrue(rule(ticino, 'U19M'))
        self.assertTrue(rule(entries['9609'], 'U19W'))
        self.assertFalse(rule(entries['9641'], 'U19M'))  # weekly training race
        self.assertFalse(rule(entries['9570'], 'U19M'))  # juniors ride with masters
        added = plan([(SWISS, list(entries.values()))], [])['newEditions']
        self.assertEqual(sorted(a['newEdition']['name'] for a in added), ['GP RSC Aaretal', 'GP TICINO 2027'])

    def test_known_race_gets_its_2027_edition(self):
        entries = SWISS.parse(SWISS_PAGE, SWISS_URL)[0]
        known = race('CH-SC-9206-M', '45. GP Osterhas', '2026-03-28', country='CH', sex='M')
        added = plan([(SWISS, entries)], [known])['newEditions']
        osterhas = [a['newEdition'] for a in added if a['newEdition'].get('source2026Id') == 'CH-SC-9206-M']
        self.assertEqual(osterhas[0]['date'], '2027-03-27')


class Belgian(unittest.TestCase):
    ROWS = [{'date': '2027-03-21', 'name': 'GUIDO REYBROUCK CLASSIC', 'discipline': 'WEG', 'category_cyclist': 'Mannen Junioren',
             'category_competition': 'MJ 2.1', 'location': 'west-vlaanderen', 'event_id': '2027009'},
            {'date': '2027-03-22', 'name': 'GUIDO REYBROUCK CLASSIC', 'discipline': 'WEG', 'category_cyclist': 'Mannen Junioren',
             'category_competition': 'MJ 2.1', 'location': 'west-vlaanderen', 'event_id': '2027010'},
            {'date': '2027-03-22', 'name': 'EEKLO', 'discipline': 'WEG', 'category_cyclist': 'Vrouwen Junioren',
             'category_competition': '1.16 (JUNIOR)', 'location': 'oost-vlaanderen', 'event_id': '2027011'},
            {'date': '2027-05-01', 'name': 'X', 'discipline': 'PISTE', 'category_cyclist': 'Mannen Junioren',
             'category_competition': '', 'location': '', 'event_id': '2027012'},
            {'date': '2026-05-01', 'name': 'OLD', 'discipline': 'WEG', 'category_cyclist': 'Mannen Junioren',
             'category_competition': 'IC 1.14', 'location': '', 'event_id': '2026001'}]

    def test_feed_rows_and_stage_days(self):
        reader = nc.BelgianCycling()
        entries = reader.parse(json.dumps(self.ROWS), reader.seeds()[0])[0]
        self.assertEqual([e['eventId'] for e in entries], ['2027009', '2027010', '2027011', '2027012'])
        self.assertFalse(entries[3]['road'])
        self.assertEqual(entries[2]['sexes'], {'U19W'})
        merged = nc.merge_day_entries('BE', entries)
        stage = [e for e in merged if e['name'] == 'GUIDO REYBROUCK CLASSIC']
        self.assertEqual((len(stage), stage[0]['date'], stage[0]['enddate']), (1, '2027-03-21', '2027-03-22'))
        self.assertTrue(reader.new_race_class(entries[2], 'U19W'))
        self.assertIn('start=2027-01-01', reader.seeds()[0])

    PDF_2027 = 'https://www.belgiancycling.be/app/uploads/2026/12/KALENDER-2027-261210.pdf'
    CALENDAR_PAGE = ('<a href="/app/uploads/2026/01/KALENDER-2026-260110.pdf">Kalender 2026</a>'
                     '<a href="https://www.belgiancycling.be/app/uploads/2026/12/reglement-2027.pdf">Reglement</a>'
                     f'<a href="{PDF_2027}">Kalender 2027</a>')

    def read(self, feed, page=None):
        reader = nc.BelgianCycling()
        pages = {reader.seeds()[0]: json.dumps(feed)}
        if page is not None:
            pages[reader.PAGE] = page
        return nc.read_calendars(Fetcher(pages), [reader], previous={'Belgian Cycling': {'entries': 0}})

    def test_empty_feed_is_not_yet_published_and_the_season_pdf_goes_to_review(self):
        results, review = self.read([], self.CALENDAR_PAGE)
        result = results['Belgian Cycling']
        self.assertEqual((result['entries'], result['pages'], result['errors']), ([], 2, []))
        self.assertTrue(result['unpublished'])
        self.assertEqual([(r['sourceUrl'], r['category']) for r in review], [(self.PDF_2027, 'pdf_2027_review')])
        stats = nc.plan(results, [], NOW, edition)['stats']['Belgian Cycling']
        self.assertTrue(stats['notYetPublished'])

    def test_empty_feed_without_a_season_pdf_is_only_not_yet_published(self):
        results, review = self.read([], '<a href="/app/uploads/2026/01/KALENDER-2026-260110.pdf">Kalender 2026</a>')
        self.assertTrue(results['Belgian Cycling']['unpublished'])
        self.assertEqual(review, [])

    def test_unreadable_calendar_page_is_reported_not_hidden(self):
        results, review = self.read([])
        self.assertFalse(results['Belgian Cycling']['unpublished'])
        self.assertIn('calendar page unavailable', review[0]['reason'])

    def test_a_live_feed_does_not_fetch_the_calendar_page(self):
        results, review = self.read(self.ROWS, self.CALENDAR_PAGE)
        result = results['Belgian Cycling']
        self.assertEqual((len(result['entries']), result['pages'], result['unpublished'], review), (4, 1, False, []))
        # The reader keeps no state from an earlier empty run.
        results, _ = self.read([], self.CALENDAR_PAGE)
        self.assertTrue(results['Belgian Cycling']['unpublished'])


class Estonia(unittest.TestCase):
    def test_road_races_only_continue_confirmed_races(self):
        reader = nc.EJL()
        entries = reader.parse(EJL_PAGE, reader.seeds()[0])[0]
        self.assertEqual([e['eventId'] for e in entries], ['330', '376', '341'])
        confirmed = race('EE-EJL-223-M', 'IX Otepää GP', '2026-04-25', country='EE', sex='M')
        unconfirmed = race('EE-EJL-241-M', 'EHL Profiles 68. Elva Tänavasõit', '2026-05-30', country='EE', sex='M',
                           bucket='review')
        added = plan([(reader, entries)], [confirmed, unconfirmed])['newEditions']
        names = sorted((a['newEdition']['name'], a['newEdition']['sex']) for a in added)
        self.assertIn(('X Otepää GP', 'M'), names)
        self.assertNotIn('Elva', ' '.join(n for n, _ in names))
        self.assertIn(('Eesti meistrivõistlused grupisõidus (M/NJ, M/NU, M/NE)', 'U19W'), names)


class Coverage(unittest.TestCase):
    def test_stored_calendar_links_belong_to_their_reader(self):
        self.assertEqual(nc.covered('https://fvascicli.eus/index.php/es/smartweb/seccion/calendario/euskadi/2026/0/0/0?modalidad=0'), 'FVC')
        self.assertEqual(nc.covered('https://rfec.com/index.php/es/smartweb/seccion/calendario/rfec/2027/0/0/0'), 'RFEC')
        self.assertEqual(nc.covered('https://www.belgiancycling.be/disciplines/weg/kalender/'), 'Belgian Cycling')
        self.assertEqual(nc.covered('https://ejl.ee/voistlused/voistluskalender/'), 'EJL')
        self.assertIsNone(nc.covered('https://www.swiss-cycling.ch/de/veranstaltungen/kalender/?race=9088&discipline=strasse'))
        self.assertIsNone(nc.covered('https://rfec.com/index.php/smartweb/inscripciones/prueba/1-X'))


if __name__ == '__main__':
    unittest.main()
