"""V19: a race whose place is unknown is still listed on the website."""
import pinned_season  # noqa: F401  (first: sets the season)
import re
import unittest
from pathlib import Path

from confirmations import TEXT_FIELDS, edition, repair_empty_text
from test_national_calendars import race

NOW = '2026-12-21T00:00:00Z'
SITE = Path(__file__).resolve().parents[2] / 'src/lib/source-updates.ts'


class MissingPlace(unittest.TestCase):
    def setUp(self):
        self.archive = {**race('NL-KNWU-97102-Ž', 'Omloop van de Veenkolonien', '2026-03-07', 'NL', 'Ž'), 'place': None}

    def test_new_edition_of_a_race_without_a_place(self):
        new = edition(self.archive, {'date': '2027-03-14', 'enddate': '2027-03-14'}, 'https://mijn.knwu.nl/calendar/events/24629', NOW)
        self.assertEqual(new['place'], '')
        self.assertEqual(new['source2026Id'], 'NL-KNWU-97102-Ž')
        self.assertIsNone(self.archive['place'])  # the archive record itself is not changed

    def test_published_races_are_repaired_once(self):
        confirmed = {'a': {'name': 'A', 'place': None, 'lat': None, 'liveLevel': None}, 'b': {'name': 'B', 'place': 'Fafe'}}
        self.assertEqual(repair_empty_text(confirmed), ['a'])
        self.assertEqual(confirmed['a'], {'name': 'A', 'place': '', 'lat': None, 'liveLevel': None})
        self.assertEqual(confirmed['b'], {'name': 'B', 'place': 'Fafe'})
        self.assertEqual(repair_empty_text(confirmed), [])

    def test_field_list_matches_the_website(self):
        listed = re.search(r'const strings = \[(.*?)\] as const', SITE.read_text(encoding='utf-8')).group(1)
        self.assertEqual(sorted(re.findall(r"'(\w+)'", listed)), sorted(TEXT_FIELDS))


if __name__ == '__main__':
    unittest.main()
