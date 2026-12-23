"""V15: Spanish junior-only regional classes and labelled youth (junior + cadet) races."""
import pinned_season  # noqa: F401  (first: sets the season)
import unittest

import national_calendars as nc
from confirmations import edition
from test_ffc_discovery import NOW


def entry(name, category, sexes, date='2027-05-16', eid='1'):
    return {'eventId': eid, 'name': name, 'date': date, 'enddate': date, 'road': True, 'sexes': set(sexes),
            'uci': False, 'category': category, 'place': 'X', 'region': '',
            'sourceUrl': f'https://www.fexciclismo.com/x/{eid}', 'calendarUrl': 'https://www.fexciclismo.com/cal'}


def plan(entries):
    reader = nc.SpanishRegion(*nc.SPANISH_REGIONS[0])
    out = nc.plan({reader.name: {'reader': reader, 'entries': entries, 'pages': 1, 'errors': []}}, [], NOW, edition)
    return reader, out


class Categories(unittest.TestCase):
    def test_listed_categories(self):
        self.assertEqual(nc.listed_categories({'category': '3.2 · Cadete, Cadete Fem., Junior, Junior Fem.'}),
                         {'cadete', 'cadete fem', 'junior', 'junior fem'})
        self.assertEqual(nc.listed_categories({'category': '(1.14) Juniores'}), set())

    def test_rules(self):
        rfec = nc.RFEC()
        self.assertTrue(rfec.new_race_class({'category': '6.5. · Junior'}, 'U19M'))
        self.assertTrue(rfec.new_race_class({'category': '14.C · Junior, Junior Fem.'}, 'U19W'))
        self.assertFalse(rfec.new_race_class({'category': '6.5. · Junior'}, 'U19W'))
        self.assertFalse(rfec.new_race_class({'category': '3.2 · Cadete, Junior'}, 'U19M'))
        self.assertTrue(rfec.youth_race({'category': '3.2 · Cadete, Cadete Fem., Junior, Junior Fem.'}, 'U19M'))
        self.assertTrue(rfec.youth_race({'category': 'CYL1.16 · Cadetes, Cadetes Fem, Junior Fem'}, 'U19W'))
        for category, sex in (('6.19. · Cadete, Escuelas , Junior', 'U19M'),
                              ('40.B · Cadete, Elite, Junior', 'U19M'),
                              ('16.C · Cadete, Cadete Fem., Junior Fem.', 'U19M'),
                              ('6.5. · Junior', 'U19M')):
            self.assertFalse(rfec.youth_race({'category': category}, sex), category)


class NewRaces(unittest.TestCase):
    def test_junior_only_regional_class_is_a_plain_new_race(self):
        _, out = plan([entry('VUELTA CICLISTA A EXTREMADURA JUNIOR MASCULINA', '6.5. · Junior', ['U19M'])])
        new = out['newEditions'][0]['newEdition']
        self.assertTrue(new['status'].startswith('New race:'))
        self.assertNotIn('openRace', new)

    def test_juniors_with_cadets_is_a_labelled_youth_race(self):
        _, out = plan([entry('CLASICA DE FIGAREDO', '3.2 · Cadete, Cadete Fem., Junior, Junior Fem.', ['U19M', 'U19W'])])
        added = {e['newEdition']['sex']: e['newEdition'] for e in out['newEditions']}
        self.assertEqual(set(added), {'U19M', 'U19W'})
        for new in added.values():
            self.assertEqual(new['openRace'], 2)
            self.assertTrue(new['status'].startswith('New youth race:'))

    def test_junior_only_field_wins_over_a_youth_field_the_same_day(self):
        _, out = plan([entry('54º TROFEO VIRGEN DEL MILAGRO', '16.C · Cadete, Cadete Fem., Junior Fem.', ['U19W'], eid='2'),
                       entry('54º TROFEO VIRGEN DEL MILAGRO', '14.C · Junior, Junior Fem.', ['U19M', 'U19W'], eid='1')])
        women = [e['newEdition'] for e in out['newEditions'] if e['newEdition']['sex'] == 'U19W']
        self.assertEqual(len(women), 1)
        self.assertNotIn('openRace', women[0])

    def test_schools_adults_and_cadet_names_stay_out(self):
        _, out = plan([entry('II CIRCUITO EXTREMABIKE', '6.19. · Cadete, Escuelas , Junior', ['U19M']),
                       entry('TROFEO CADETES SANT ONOFRE', '16.C · Cadete, Cadete Fem., Junior Fem.', ['U19W'], eid='3')])
        self.assertEqual(out['newEditions'], [])

    def test_tidy_keeps_youth_races(self):
        confirmed = {'c': {'id': 'c', 'name': 'CLASICA DE FIGAREDO', 'type': 'Road race', 'date': '2027-09-18',
                           'enddate': '2027-09-18', 'status': nc.YOUTH_STATUS, 'openRace': 2}}
        self.assertEqual(nc.tidy_new_races(confirmed, NOW, {'changes': []}), [])
        self.assertIn('c', confirmed)


if __name__ == '__main__':
    unittest.main()
