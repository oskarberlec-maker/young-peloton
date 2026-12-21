"""V14: event pages a national calendar already covers are not fetched one by one."""
import pinned_season  # noqa: F401  (first: sets the season)
import unittest

import national_calendars as nc
from test_reporting import BODIES, URLS
from test_v11 import Pipeline

SWISS = 'https://www.swiss-cycling.ch/de/veranstaltungen/kalender/?race=9667&discipline=strasse&complete_year=true'


class EventPages(unittest.TestCase):
    def test_pages_that_only_repeat_the_calendar(self):
        for url, reader in ((SWISS, 'Swiss Cycling'),
                            ('https://swisscycling.ch/de/veranstaltungen/kalender/?race=9088&discipline=strasse', 'Swiss Cycling'),
                            ('https://mijn.knwu.nl/calendar/events/24606', 'KNWU'),
                            ('https://ejl.ee/voistlus/223', 'EJL')):
            self.assertEqual(nc.calendar_event_page(url), reader, url)

    def test_calendars_and_other_pages_are_still_read(self):
        for url in ('https://www.swiss-cycling.ch/de/veranstaltungen/kalender/?discipline=strasse&y=2027&complete_year=true',
                    'https://www.swiss-cycling.ch/de/news/?race=1',
                    'https://mijn.knwu.nl/calendar',
                    'https://ejl.ee/voistlused/voistluskalender/',
                    'https://example.org/voistlus/223',
                    URLS['faun']):
            self.assertIsNone(nc.calendar_event_page(url), url)


class Scan(unittest.TestCase):
    scan = Pipeline.scan

    def test_covered_event_page_is_not_fetched(self):
        race = {'id': 'CH-1', 'name': 'GP Swiss Junior', 'date': '2026-05-01', 'enddate': '2026-05-01',
                'countryCode': 'CH', 'sex': 'M', 'sourceUrl': SWISS}
        report, state = self.scan({**{u: BODIES[k] for k, u in URLS.items()}}, extra_races=[race])
        self.assertEqual(report['sourceOutcomes'].get('nationalCalendarEvent'), 1)
        self.assertEqual(report['nationalCalendarEventPages'], 1)
        self.assertNotIn(SWISS, [item.get('sourceUrl') for item in report['review']])


if __name__ == '__main__':
    unittest.main()
