"""V24: where the races are: the FFC's own map and the list of European places."""
import pinned_season  # noqa: F401  (first: sets the season)
import unittest

import ffc_discovery as fd
import locations as loc
import scheduling
from core import Page
from test_ffc_discovery import NOW, URLS
from test_v22 import MAP, OPEN_NAME, OpenRaceScan, open_page


def race(country, place, region='', **more):
    return {'id': 'x', 'name': 'Race', 'countryCode': country, 'place': place, 'region': region, 'lat': None, 'lon': None, 'precision': '', **more}


class FederationMap(unittest.TestCase):
    def test_the_point_of_the_event_page(self):
        found = fd.detail(Page(open_page()), URLS['brenne'], NOW)
        self.assertEqual((found['lat'], found['lon'], found['precision'], found['place']), (46.78912, 1.20345, 'town', 'Indre'))

    def test_no_usable_point(self):
        for shown in ('', MAP.replace('46,78912', '0').replace('1,20345', '0'), MAP.replace('46,78912', 'n/a'),
                      MAP.replace('46,78912', '16,25').replace('1,20345', '-61,59'), MAP + MAP.replace('46,78912', '48,1')):
            self.assertIsNone(fd.town_point(Page(shown)), shown)
            found = fd.detail(Page(open_page().replace(MAP, shown)), URLS['brenne'], NOW)
            self.assertEqual((found['lat'], found['precision']), (None, ''))
        self.assertIsNotNone(fd.town_point(Page(MAP + MAP)))

    def test_a_page_read_before_the_map_was_known_is_read_again(self):
        found = fd.detail(Page(open_page()), URLS['brenne'], NOW)
        record = {'status': 'ok', 'readerVersion': 11, 'ffcDetail': found}
        self.assertIsNotNone(scheduling.settled_open_race(record, 11))
        self.assertIsNone(scheduling.settled_open_race({**record, 'ffcDetail': {**found, 'lat': None}}, 11))


class FrenchTowns(unittest.TestCase):
    def test_the_town_in_the_name_near_the_point(self):
        for name, lat, lon, town in (
                ('GRAND PRIX DE LA VILLE DE ROANNE OPEN 2/3 ACCESS 1/2/3/4', 46.04, 4.07, 'Roanne'),
                ('ST BONNET LE COURREAU - PRIX DE LA ST BARTHELEMY', 45.66, 3.95, 'Saint-Bonnet-le-Courreau'),
                ('GRAND PRIX DE ROMANS', 45.05, 5.05, 'Romans-sur-Isère'),
                ('MONTLOUIS/LOIRE - Conneuil - Access + Femmes', 47.39, 0.83, 'Montlouis-sur-Loire'),
                ('Prix Roland Cornet', 44.93, 2.44, None), ('TOUR DE BASSE NAVARRE', 43.24, -0.82, None),
                # The town of that name is at the other end of the country.
                ('GRAND PRIX DE LA VILLE DE ROANNE', 48.1, -1.7, None)):
            self.assertEqual(loc.french_town(name, lat, lon), town, name)


class Places(unittest.TestCase):
    def near(self, found, lat, lon):
        self.assertIsNotNone(found)
        self.assertLess(loc.distance(found.lat, found.lon, lat, lon), 15, found)

    def test_plain_towns(self):
        for country, place, region, lat, lon in (
                ('ES', 'BERGARA', 'GIPUZKOA', 43.12, -2.41), ('ES', 'ARTA', 'BALEARES', 39.69, 3.35), ('ES', 'LLODIO LAUDIO', 'ALAVA', 43.14, -2.96),
                ('ES', 'CASAR DE CACERES', 'CACERES', 39.56, -6.42), ('CH', 'Ehrendingen AG', '', 47.50, 8.35), ('DK', 'Ørbæk', '', 55.26, 10.67),
                ('PT', 'S. João de Ver', '', 40.95, -8.55), ('DE', 'Reute', 'BAD', 48.08, 7.82), ('BE', 'TONGEREN-BORGLOON', 'Limburg', 50.78, 5.44)):
            with self.subTest(place):
                self.near(loc.find(country, place, region), lat, lon)

    def test_the_region_decides(self):
        self.near(loc.find('ES', 'VIELLA- SIERO', 'ASTURIAS'), 43.39, -5.78)
        self.near(loc.find('ES', 'LA PALMA (MURCIA)'), 37.69, -.96)
        self.assertIsNone(loc.find('ES', 'BERGARA', 'SEVILLA'))

    def test_several_places_in_one(self):
        self.near(loc.find('ES', 'PAMPLONA - MUTILVA', 'NAVARRA'), 42.82, -1.64)
        # One village with a hyphen, not Uharte next to Pamplona.
        self.near(loc.find('ES', 'UHARTE-ARAKIL', 'NAVARRA'), 42.93, -1.96)
        self.assertEqual(loc.find('CY', 'Limassol district').kind, 'a')

    def test_what_stays_without_a_position(self):
        for country, place in (('DE', 'Wangen'), ('GR', 'ΗΡΑΚΛΕΙΟ'), ('DK', 'Nr Søby Cykel Klub'), ('IT', "VARIE LOCALITA'"), ('CH', ''), ('CH', None), ('XX', 'Bern')):
            self.assertIsNone(loc.find(country, place), place)


class Locate(unittest.TestCase):
    POINT = {'FR-FFC-1': (46.04, 4.07, 'Loire')}

    def located(self, item, points=None):
        races = {'x': item}
        changed = loc.locate(races, points or {})
        self.assertEqual(loc.locate(races, points or {}), [], 'a second run must not change anything')
        return changed, races['x']

    def test_a_calendar_race(self):
        changed, found = self.located(race('ES', 'BERGARA', 'GIPUZKOA', officialEventId='ES-RFEC-12345', sourceUrl='https://yosoyciclista.com/'))
        self.assertEqual((changed, found['precision'], found['place'], found['region']), (['x'], 'town', 'BERGARA', 'GIPUZKOA'))
        self.assertEqual(self.located(race('CY', 'Limassol district'))[1]['precision'], 'area')
        # The centre of a country is not a position; a known one stays.
        self.assertEqual(self.located(race('ES', 'BERGARA', lat=40.4, lon=-3.7, precision='country'))[0], ['x'])
        self.assertEqual(self.located(race('ES', 'BERGARA', lat=43.0, lon=-2.4, precision='town'))[0], [])
        self.assertEqual(self.located(race('DE', 'Wangen'))[0], [])

    def test_a_french_race(self):
        new = race('FR', 'Loire', officialEventId='FR-FFC-1', name='GRAND PRIX DE LA VILLE DE ROANNE OPEN 2/3')
        _, found = self.located(new, self.POINT)
        self.assertEqual((found['lat'], found['lon'], found['precision'], found['place'], found['region']), (46.04, 4.07, 'town', 'Roanne', 'Loire'))
        _, found = self.located(race('FR', 'Loire', officialEventId='FR-FFC-1', name='Souvenir Paul Durand'), self.POINT)
        self.assertEqual((found['lat'], found['place'], found['region']), (46.04, 'Loire', ''))

    def test_a_department_is_not_the_town_of_that_name(self):
        for department in ('Indre', 'Vienne'):
            self.assertIsNotNone(loc.find('FR', department))
            self.assertEqual(self.located(race('FR', department, officialEventId='FR-FFC-2'), self.POINT)[0], [])
        self.assertEqual(self.located(race('FR', 'Locminé'))[1]['precision'], 'town')

    def test_a_race_known_from_the_last_edition(self):
        known = dict(sourceUrl='https://competitions.ffc.fr/calendrier/competition/2027/4436272001/classic/', name='Classic')
        points = {'FR-FFC-4436272001': self.POINT['FR-FFC-1']}
        # The centre of the department gives way to the town; the town of the last edition stays until the race moves.
        self.assertEqual(self.located(race('FR', '', 'Loire', lat=45.7, lon=4.2, precision='area', **known), points)[1]['lat'], 46.04)
        self.assertEqual(self.located(race('FR', 'Riorges', 'Loire', lat=46.045, lon=4.04, precision='town', **known), points)[0], [])
        _, moved = self.located(race('FR', 'Feurs', 'Loire', lat=45.74, lon=4.23, precision='town', **known), points)
        self.assertEqual((moved['lat'], moved['place']), (46.04, 'Loire'))

    def test_the_address_of_the_organiser_is_not_the_race(self):
        # The FFC shows both races at the committee's office in Marseille, 98 km from the department in their name.
        office = {'FR-FFC-1': (43.34903, 5.43399, 'Bouches-du-Rhône')}
        published = dict(officialEventId='FR-FFC-1', lat=43.34903, lon=5.43399, precision='town')
        for name, town in (('Classic Région Sud U19 - Hautes Alpes - Veynes - Superdévoluy', 'Veynes'),
                           ('Classic Région Sud U19 - HAUTES ALPES - LE DEVOLUY', 'Dévoluy')):
            for place, region in (('', 'Hautes-Alpes'), ('Bouches-du-Rhône', '')):  # the last edition's region, or a new race
                _, found = self.located(race('FR', place, region, name=name, **published), office)
                self.assertEqual((found['place'], found['region'], found['precision']), (town, 'Hautes-Alpes', 'town'))
                self.assertLess(loc.distance(found['lat'], found['lon'], 44.6, 5.9), 25)
        # No town in the name: the middle of the department, unless the last edition knew better.
        _, found = self.located(race('FR', 'Bouches-du-Rhône', name='Tour des Hautes-Alpes', **published), office)
        self.assertEqual((found['place'], found['precision'], found['lat']), ('Hautes-Alpes', 'area', 44.58))
        known = {**published, 'lat': 44.56, 'lon': 6.08}
        self.assertEqual(self.located(race('FR', 'Gap', 'Hautes-Alpes', name='Tour des Hautes-Alpes', **known), office)[0], [])

    def test_a_start_next_door_and_a_name_with_other_meanings(self):
        for name, point in (("TOUR DE L'ILLE ET VILAINE", (48.08, -0.76, 'Mayenne')), ('Tour des Landes U19', (44.6, -0.5, 'Gironde')),
                            ("La côte d'Or Classic U19", (47.433, 4.421, "Côte-d'Or"))):
            self.assertEqual(loc.race_point(name, *point), (*point, 'town', loc.MOVED_KM), name)


class PublishedLocation(OpenRaceScan):
    """One whole run: the point reaches the website, the change history stays silent."""
    test_published_and_then_read_weekly = test_a_new_date_in_the_calendar_is_read_the_same_day = test_a_new_name_keeps_the_race = None

    def test_position_without_a_history_entry(self):
        self.pages[URLS['brenne']] = open_page().replace(MAP, '')
        self.assertEqual(self.scan()[0]['locationsFilled'], 0)
        self.assertIsNone(self.published[OPEN_NAME]['lat'])
        before = (self.folder / 'history.json').read_text(encoding='utf-8')
        self.pages[URLS['brenne']] = open_page()
        status, asked = self.scan()
        self.assertIn(URLS['brenne'], asked)
        self.assertEqual((status['locationsFilled'], status['updatedRaces'], self.published[OPEN_NAME]['lat']), (1, 0, 46.78912))
        self.assertEqual((self.folder / 'history.json').read_text(encoding='utf-8').count('"raceId"'), before.count('"raceId"'))


if __name__ == '__main__':
    unittest.main()
