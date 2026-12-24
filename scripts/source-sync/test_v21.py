"""V21: Denmark (Sportstiming), Great Britain (The British Continental) and Hungary (MKSZ, organisers' sites)."""
import pinned_season  # noqa: F401  (first: sets the season)
import datetime as dt
import json
import unittest
from unittest import mock

import event_lists as el
import national_calendars as nc
import transport
from test_national_calendars import race as a_race
from test_v20 import published, run

DCU, TBC, MKSZ, MATRA = el.EVENT_LISTS


def race(id, name, date, countryCode, **fields):
    return a_race(id, name, date, countryCode, **fields)


class Pages:
    """A fetcher that answers from a dict and remembers what was asked."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def get(self, url, previous, **_):
        self.asked.append(url)
        return {'body': self.pages[url].encode(), 'finalUrl': url}


def events_page(*events):
    listed = [{'Date': date, 'Name': name, 'EventTypeName': kind, 'Location': place, 'LinkEvent': f'/event/{number}', 'RegStatus': 1}
              for number, date, name, kind, place, _, _ in events]
    places = [{'id': number, 'lat': lat, 'lng': lon, 'type': 'Cycling_Road'} for number, *_, lat, lon in events]
    return (f'<script>var listData = {json.dumps({"TotalResults": len(events), "Events": listed})};\n'
            f'        var geo = {json.dumps(places)};</script>')


def race_page(date, where, *classes):
    links = ''.join(f'<a data-bs-toggle="collapse" href="#distanceCollapse{i}" class="collapsed">\n {c}</a>' for i, c in enumerate(classes))
    return (f'<td class="eventpage-header-icontext">\n{date}</td><td class="eventpage-header-icontext">\n{where}</td>'
            f'<td class="eventpage-header-icontext">Lap-l&#248;b</td>{links}')


class Denmark(unittest.TestCase):
    ROAD = 'Landevejscykling'

    def entries(self, *events):
        return DCU.parse(events_page(*events), DCU.PAGE)[0]

    def test_danish_road_races_only(self):
        entries = self.entries(
            (20360, '2027-04-11', 'Meldgaardløbet 2027 - Rødekro CC', self.ROAD, 'Rødekro', 55.06, 9.32),
            (19870, '2027-04-24', 'SWE Cup Landsväg #1', self.ROAD, 'Kinnekulle', 58.60, 13.41),
            (19210, '2027-08-29', 'Bornholm Rundt 2027', self.ROAD, 'Rønne', 55.10, 14.70),
            (19358, '2027-04-25', 'En Forårsdag i Gudenådalen 2027 (Motion)', self.ROAD, 'Ulstrup', 56.39, 9.79),
            (19741, '2027-03-12', 'B&U Distriktstræningslejr Horsens 2027', self.ROAD, 'Horsens', 55.87, 9.92),
            (20173, '2027-06-06', 'SWE Cup Landsväg #6', self.ROAD, None, None, None),
            (18751, '2027-04-11', 'Løb 2027', 'Løb', 'Aars', 56.79, 9.49),
            (18752, '2026-12-26', 'Vinterløb', self.ROAD, 'Aars', 56.79, 9.49),
            (20400, '2027-06-12', 'Esbjerg CR 2027 - JFM TT - AFLYST', self.ROAD, 'Esbjerg', 55.47, 8.45))
        self.assertEqual([e['eventId'] for e in entries], ['20360', '19210', '20173', '20400'])
        self.assertEqual((entries[0]['place'], entries[0]['enddate'], entries[0]['sourceUrl']),
                         ('Rødekro', None, 'https://www.sportstiming.dk/event/20360'))
        self.assertEqual((entries[3]['kind'], entries[3]['cancelled']), ('Time trial', True))

    def test_a_changed_page_is_an_error_not_an_empty_calendar(self):
        with self.assertRaises(ValueError):
            DCU.parse('<html>Events</html>', DCU.PAGE)

    def test_classes(self):
        for label, expected in (
                ('U19', {'U19M': 'junior'}), ('U19P', {'U19W': 'junior'}), ('U19 (U19, U17, D)', {'U19M': 'junior'}),
                ('Bording Cup Junior Herre (U19)', {'U19M': 'junior'}), ('U19 Piger/Girls 2008-2009 (U19P)', {'U19W': 'junior'}),
                ('Elite (A,B,U19)', {'U19M': 'open'}), ('Bording Cup Ladies (DA,DB,U19P, U23P)', {'U19W': 'open'}),
                ('Aben Klasse (B, C, D, Master Herre A, DA, U19P, U17, U19)', {'U19M': 'open', 'U19W': 'open'}),
                ('Ungdom (U17P, U19P)', {'U19W': 'youth'}), ('Herre gruppe A - licensryttere fra U19 og op til 59 år.', {'U19M': 'open'}),
                # Age groups of mass rides and club evenings.
                ('U19 Drenge/Piger', {}), ('23 km (U19/Voksen &amp; Senior)', {}), ('Master Herre A', {}), ('U17P', {})):
            with self.subTest(label):
                self.assertEqual(DCU.field(el._text(label)), expected)

    def test_race_page(self):
        entry = {'eventId': '20287', 'date': '2027-05-06', 'enddate': None}
        found = DCU.parse_detail(race_page('6. maj 2027 -<br />\n8. maj 2027', 'Odder<br />\nDanmark', 'U19', 'U19P', 'U17'), entry)
        self.assertEqual((found['sexes'], found['days'], found['enddate'], found['classes']),
                         ({'U19M', 'U19W'}, 3, '2027-05-08', ['U19', 'U19P']))
        swedish = DCU.parse_detail(race_page('Torsdag 6. maj 2027', 'Visby<br />Sverige', 'U19'), entry)
        self.assertEqual(swedish['sexes'], set())
        self.assertIsNone(DCU.parse_detail(race_page('Fredag 7. maj 2027', 'Odder<br />Danmark', 'U19'), entry))  # another day than the list
        self.assertIsNone(DCU.parse_detail('<html>Tidtagning og onlinetilmelding</html>', entry))

    def test_stage_race_continues_its_stages_with_the_last_day_from_the_page(self):
        entries = self.entries((20399, '2027-08-05', 'CAMPIONE HOLSTEBRO TOURS 2027', self.ROAD, 'Holstebro', 56.36, 8.62))
        page = race_page('5. august 2027 -<br />8. august 2027', 'Holstebro<br />Danmark', 'A', 'U19', 'U19P')
        fetcher = Pages({'https://www.sportstiming.dk/event/20399': page})
        cache = nc.fetch_details(fetcher, DCU, entries, today=dt.date(2026, 12, 24))
        self.assertEqual(cache['20399']['days'], 4)
        known = [race(id=f'DK-{i}', countryCode='DK', name=f'CAMPIONE HOLSTEBRO TOURS 2026 -{i}. ETAPE - Landevejsløb/Road Race', sex='M',
                      date=f'2026-07-{29 + i}', enddate=f'2026-07-{29 + i}', type='Etapna dirka') for i in (1, 2)]
        out = published(run(DCU, entries, known))
        self.assertEqual([(r['date'], r['enddate'], r['sex'], r['source2026Id'], r['type'], r['officialEventId']) for r in out],
                         [('2027-08-05', '2027-08-08', 'M', 'DK-1', 'Etapna dirka', 'DK-DCU-20399'),
                          ('2027-08-05', '2027-08-08', 'U19W', '', 'Stage race', 'DK-DCU-20399')])
        # The next day the page is not read again, and the last day is still known.
        again = self.entries((20399, '2027-08-05', 'CAMPIONE HOLSTEBRO TOURS 2027', self.ROAD, 'Holstebro', 56.36, 8.62))
        nc.fetch_details(fetcher, DCU, again, cache=cache, today=dt.date(2026, 12, 25))
        self.assertEqual((again[0]['enddate'], len(fetcher.asked)), ('2027-08-08', 1))
        self.assertEqual(published(run(DCU, again, known + out)), [])

    def test_names_of_one_race(self):
        for first, second in (('Tour de Himmelfart 2026 - Etape 2 Gadeløb', 'Tour de Himmelfart 2027'),
                              ('Silkeborgløbet powered by JYSK & Surpas', 'REMA 1000 Silkeborgløbet 2027'),
                              ('Haderslev Starup CK 2026', 'Haderslev Starup CK 2027 - JFM Linieløb'),
                              ('Rønde Sparekasse Licensløb 2026 - CK Djurs - ikke A', 'CK Djurs 2027 - ikke A'),
                              ('DM i linjeløb 2026 - Herning', 'DM Elite Linieløb - CK Aarhus 2027')):
            with self.subTest(second):
                self.assertEqual(nc.race_key('DK', first), nc.race_key('DK', second))
        self.assertNotEqual(nc.race_key('DK', 'Nyborg 2026'), nc.race_key('DK', 'Nyborg 2027 - Demin Cup #3'))
        self.assertNotEqual(nc.race_key('DK', 'U23 Herre DM Linieløb 2027'), nc.race_key('DK', 'DM Elite Linieløb 2027'))

    def test_open_race_says_so(self):
        entries = self.entries((20405, '2027-08-13', 'GADELØB 2027 - Skive', self.ROAD, 'Skive', 56.57, 9.03))
        nc.fetch_details(Pages({entries[0]['sourceUrl']: race_page('Fredag 13. august 2027', 'Skive<br />Danmark', 'Elite (A,B,U19)')}),
                         DCU, entries, today=dt.date(2026, 12, 24))
        new, = published(run(DCU, entries, []))
        self.assertEqual((new['openRace'], new['type'], new['country'], new['place'], new['status']), (1, 'Criterium', 'Danska', 'Skive', nc.OPEN_STATUS))


def feed(*events):
    out = ['BEGIN:VCALENDAR', 'VERSION:2.0']
    for number, start, end, summary, *more in events:
        slug = f'race-{number}'
        out += ['BEGIN:VEVENT', f'UID:race-{number}@stats.thebritishcontinental.co.uk', f'DTSTART;VALUE=DATE:{start}', f'DTEND;VALUE=DATE:{end}',
                'SUMMARY:' + summary.replace(',', '\\,'), *more, 'DESCRIPTION:Results\\, start list and history: https://stats.thebritishcon',
                ' tinental.co.uk/races/x', f'URL:https://stats.thebritishcontinental.co.uk/races/{slug}', 'END:VEVENT']
    return '\r\n'.join(out + ['END:VCALENDAR'])


class GreatBritain(unittest.TestCase):
    JUNIOR = 'National Junior Only'

    def entries(self, *events):
        return TBC.finalize(TBC.parse(feed(*events), TBC.FEED)[0])

    def test_feed(self):
        entries = self.entries(
            (1, '20270813', '20270816', f"Fenwick's Junior Tour of Mendip (Open, {self.JUNIOR})"),
            (2, '20270321', '20270322', "11th CAMS Women's CiCLE Classic (Women, Elite)", 'LOCATION:Melton Mowbray'),
            (3, '20270425', '20270426', 'Rutland-Melton CiCLE Classic (Open, UCI 1.2)'),
            (4, '20270626', '20270627', 'National Junior Time Trial Championships (Women, UCI CN)'),
            (5, '20260321', '20260322', f'12th CAMS Junior CiCLE Classic (Open, {self.JUNIOR})'),
            (6, '20270530', '20270531', 'South Cerney Kermesse (Women, Advance)', 'STATUS:CANCELLED'))
        self.assertEqual([(e['eventId'], e['date'], e['enddate'], e['place'], e['cancelled']) for e in entries],
                         [('1', '2027-08-13', '2027-08-15', '', False), ('2', '2027-03-21', '2027-03-21', 'Melton Mowbray', False),
                          ('4', '2027-06-26', '2027-06-26', '', False), ('6', '2027-05-30', '2027-05-30', '', True)])
        self.assertEqual((entries[0]['fields'], entries[0]['confirmedOnly']), ({'U19M': 'junior', 'U19W': 'known'}, {'U19W'}))
        self.assertEqual((entries[2]['fields'], entries[2]['confirmedOnly']), ({'U19W': 'junior'}, set()))
        with self.assertRaises(ValueError):
            TBC.parse('<html>Just a moment...</html>', TBC.FEED)

    def test_junior_race_is_published_and_names_its_source(self):
        known = race(id='GB-1', countryCode='GB', name='12th ANEXO/CAMS Junior CiCLE Classic', sex='M', date='2026-03-22', enddate='2026-03-22',
                     place='Melton Mowbray, Leicestershire')
        entries = self.entries((1130, '20270321', '20270322', f'13th CAMS Junior CiCLE Classic (Open, {self.JUNIOR})', 'LOCATION:Melton Mowbray'),
                               (4052, '20270620', '20270621', f'Harrogate Nova Road Race (Open, {self.JUNIOR})'))
        first, second = published(run(TBC, entries, [known]))
        self.assertEqual((first['source2026Id'], first['sex'], first['place'], first['status']),
                         ('GB-1', 'M', 'Melton Mowbray, Leicestershire', '2027 dates published in the road race calendar of The British Continental.'))
        self.assertEqual((second['sex'], second['officialEventId'], second['status']),
                         ('U19M', 'GB-TBC-4052', 'New race: 2027 dates published in the road race calendar of The British Continental.'))

    def test_adult_races_only_continue_confirmed_junior_races(self):
        def known(**fields):
            return race(countryCode='GB', sex='M/Ž', **fields)
        entries = self.entries((3125, '20270615', '20270616', 'Fort Vale Colne Grand Prix (Women, Elite)'), (3126, '20270615', '20270616', 'Fort Vale Colne Grand Prix (Open, Elite)'),
                               (4068, '20270228', '20270301', 'Clayton Spring Classic (Open, Challenge)'), (3099, '20270314', '20270315', 'Evesham Vale Road Race (Open, Advance)'),
                               (525, '20270214', '20270215', 'Portsdown Classic (Open, Advance)'))
        races = [known(id='GB-1', name='Fort Vale Colne Grand Prix', date='2026-06-16', enddate='2026-06-16'),
                 known(id='GB-2', name='Clayton Spring Classic Handicap 2026 sponsored by PMM', date='2026-02-22', enddate='2026-02-22'),
                 known(id='GB-3', name='Evesham Vale Road Race', date='2026-03-15', enddate='2026-03-15', bucket='review')]
        out = run(TBC, entries, races)
        self.assertEqual({(r['source2026Id'], r['sex'], r['date']) for r in published(out)},
                         {('GB-1', 'M/Ž', '2027-06-15'), ('GB-2', 'M/Ž', '2027-02-28')})
        self.assertEqual(out['unmatched'], [])  # adult races are counted, not listed
        self.assertEqual(published(run(TBC, entries, races + published(out))), [])

    def test_junior_womens_round_in_an_adult_race(self):
        entries = self.entries((4052, '20270620', '20270621', f'Harrogate Nova Road Race (Open, {self.JUNIOR})'), (4067, '20270620', '20270621', 'Harrogate Nova Road Race (Women, Advance)'),
                               (4042, '20270530', '20270531', 'South Cerney Kermesse (Women, Advance)'), (1129, '20270321', '20270322', "11th CAMS Women's CiCLE Classic (Women, Elite)"))
        page = 'https://stats.thebritishcontinental.co.uk/races/race-'
        fetcher = Pages({page + '4067': f'<meta content="{page}4067"><p>Round 3 of the Junior Women Road Series. From British Cycling&#x27;s 2027 series calendar</p>',
                         page + '4042': f'<meta content="{page}4042"><p>Women, Advance</p>'})
        nc.fetch_details(fetcher, TBC, entries, today=dt.date(2026, 12, 24))
        self.assertEqual(sorted(fetcher.asked), [page + '4042', page + '4067'])
        out = {r['officialEventId']: r for r in published(run(TBC, entries, []))}
        self.assertEqual(set(out), {'GB-TBC-4052', 'GB-TBC-4067'})
        self.assertEqual((out['GB-TBC-4067']['sex'], out['GB-TBC-4067']['openRace']), ('U19W', 1))
        self.assertTrue(out['GB-TBC-4067']['status'].endswith('every licensed rider can enter; 2027 dates published in the road race calendar of The British Continental.'))

    def test_championships_change_their_town(self):
        known = [race(id=f'GB-{s}', countryCode='GB', name=f'National Junior Road Race Championships 2026 — {n}', sex=s, date='2026-07-05', enddate='2026-07-05',
                      place='Harrogate, North Yorkshire', lat=54.0, lon=-1.5) for s, n in (('M', 'Junior Open'), ('Ž', 'Junior Women'))]
        entries = self.entries((4060, '20270627', '20270628', 'National Junior Road Race Championships (Open, UCI CN)'), (4061, '20270627', '20270628', 'National Junior Road Race Championships (Women, UCI CN)'),
                               (537, '20270627', '20270628', 'National Road Race Championships (Open, UCI CN)'))
        out = published(run(TBC, entries, known))
        self.assertEqual([(r['source2026Id'], r['sex'], r['place'], r['lat']) for r in out], [('GB-M', 'M', '', None), ('GB-Ž', 'Ž', '', None)])

    def test_northern_irish_names_are_unchanged(self):
        self.assertEqual(nc.race_key('GB', 'Mountnugent Grand Prix 2026'), nc.irish_key('Mountnugent GP'))

    def test_crawl_delay(self):
        """robots.txt of the calendar's host asks for five seconds between requests."""
        fetcher, waits = transport.Fetcher(), []
        fetcher.last = {'stats.thebritishcontinental.co.uk': 100.0, 'www.sportstiming.dk': 100.0}
        with mock.patch('transport.time.sleep', waits.append), mock.patch('transport.time.monotonic', return_value=100.0), \
                mock.patch.object(fetcher, 'safe', side_effect=ValueError):
            for url in (TBC.FEED, DCU.PAGE):
                with self.assertRaises(ValueError):
                    fetcher.get(url, {})
        self.assertEqual(waits, [5.0, 1.0])


def hungarian(number, start, end, name, types, status='EventScheduled', place='Pécs - Sétatér'):
    return (f'<div id="event_{number}_0" class="eventon_list_event evo_eventtop scheduled event" data-event_id="{number}">'
            f"<div class=\"evo_event_schema\" style=\"display:none\" ><a itemprop='url'  href='https://bringasport.hu/verseny/e{number}/'></a>"
            f'<meta itemprop=\'startDate\' content="{start}" /><meta itemprop=\'endDate\' content="{end}" />'
            f'<meta itemprop=\'eventStatus\' content="https://schema.org/{status}" />'
            f'<div style="display:none" itemprop="location" itemscope><span itemprop="name">{place}</span></div></div>'
            f'<a id="x" class="desc_trig {types} sin_val evcal_list_a"><span class=\'evoet_title evcal_event_title\' itemprop=\'name\'>{name}</span></a></div>')


class Hungary(unittest.TestCase):
    def entries(self, *events):
        return MKSZ.parse('<div class="ajde_evcal_calendar eventon">' + ''.join(hungarian(*e[:5], **(e[5] if len(e) > 5 else {})) for e in events), MKSZ.PAGE)[0]

    def test_calendar(self):
        entries = self.entries((1, '2027-3-14', '2027-3-14', 'XIII. Szekszárd GP', 'evo_orszagut evo_mksz-akkreditalt'),
                               (2, '2027-1-10', '2027-1-10', 'Cyclo-cross OB', 'evo_cyclo-cross evo_mksz'),
                               (3, '2027-9-20T09:00+1:00', '2027-9-20T18:00+1:00', 'Pécs Kritérium &#8211; MK', 'evo_orszagut', {'status': 'EventCancelled'}),
                               (4, '2027-8-13', '2027-8-14', 'Nations Cup Hungary', 'evo_orszagut evo_uci evo_uci-2-ncup'),
                               (5, '2027-5-16', '2027-5-16', 'IV. Zsolnay Kupa', 'evo_orszagut', {'status': 'EventPostponed'}),
                               (6, '2026-10-4', '2026-10-4', 'XXXVI. Turul Kupa', 'evo_orszagut'))
        self.assertEqual([(e['date'], e['name'], e['road'], e['cancelled'], e['pending'], e['uci']) for e in entries],
                         [('2027-03-14', 'XIII. Szekszárd GP', True, False, False, False), ('2027-01-10', 'Cyclo-cross OB', False, False, False, False),
                          ('2027-09-20', 'Pécs Kritérium – MK', True, True, False, False), ('2027-08-13', 'Nations Cup Hungary', True, False, False, True),
                          ('2027-05-16', 'IV. Zsolnay Kupa', True, False, True, False)])
        self.assertEqual((entries[2]['kind'], entries[0]['place']), ('Criterium', 'Pécs - Sétatér'))
        with self.assertRaises(ValueError):
            MKSZ.parse('<html>Karbantartás</html>', MKSZ.PAGE)

    def fields(self, text):
        page = f'<div id="event_7_0" class="eventon_list_event"> … <div class="evcal_evdata_cell eventon_full_description">{text}</div><div class="evo_metarow_organizer">U19</div>'
        found = MKSZ.parse_detail(page, {'eventId': '7', 'enddate': '2027-03-14'})
        return found['fields'] if found else None

    def test_race_announcement(self):
        for text, expected in (
                ('<li>Fiú: U13, U15, U17, U19, Elit/U23</li><tr><td>U19</td><td>18 kör</td></tr><tr><td>WU19, WE</td><td>18 kör</td></tr>', {'U19M': 'junior', 'U19W': 'open'}),
                ('<p>12:00 WU-17, WU-19 20 kör</p><p>13:45 U-19 40 kör</p>', {'U19W': 'youth', 'U19M': 'junior'}),
                # Age groups explained, all classes in one line, or no class at all: nothing is claimed.
                ('<li>U19: 17-18 év, 2009-2010 között születettek</li>', {'U19M': 'known'}),
                ('<td>U19 / WU19</td><td>17–18</td><td>2009–2010</td>', {'U19M': 'known', 'U19W': 'known'}),
                ('<li>WU13, WU15, WU17, WU19</li>', {'U19W': 'known'}),
                ('<iframe src="Versenykiiras.pdf"></iframe>', {'U19M': 'known', 'U19W': 'known'})):
            with self.subTest(text):
                self.assertEqual(self.fields(text), expected)
        self.assertIsNone(MKSZ.parse_detail('<html></html>', {'eventId': '7', 'enddate': '2027-03-14'}))

    def test_announcement_without_classes_continues_known_races_only(self):
        entries = self.entries((1, '2027-3-14', '2027-3-14', 'XIII. Szekszárd GP', 'evo_orszagut'), (2, '2027-4-10', '2027-4-10', 'XXXV. Tarjáni Időfutam', 'evo_orszagut'),
                               (3, '2027-4-17', '2027-4-17', 'I. Új Verseny', 'evo_orszagut'), (4, '2027-7-17', '2027-7-17', 'Mórahalmi Kritérium', 'evo_orszagut'))
        def page(number, text):
            return f'<div id="event_{number}_0"> eventon_full_description {text} evo_metarow_organizer'
        nc.fetch_details(Pages({f'https://bringasport.hu/verseny/e{n}/': page(n, '<tr><td>U19</td><td>18 kör</td></tr>' if n == 4 else '<p>PDF</p>') for n in (1, 2, 3, 4)}),
                         MKSZ, entries, today=dt.date(2027, 2, 24))
        known = [race(id='HU-1', countryCode='HU', name='XII. Szekszárd GP', sex='M/Ž', date='2026-03-15', enddate='2026-03-15'),
                 race(id='HU-2', countryCode='HU', name='Időfutam Tarján', sex='M/Ž', date='2026-04-11', enddate='2026-04-11')]
        out = run(MKSZ, entries, known)
        self.assertEqual([(r['source2026Id'], r['sex'], r['name'], r['type']) for r in published(out)],
                         [('HU-1', 'M/Ž', 'XIII. Szekszárd GP', known[0]['type']), ('HU-2', 'M/Ž', 'XXXV. Tarjáni Időfutam', known[1]['type']),
                          ('', 'U19M', 'Mórahalmi Kritérium', 'Criterium')])
        self.assertEqual(published(out)[2]['country'], 'Madžarska')

    def test_organiser_site(self):
        def page(title):
            return f'<meta property="og:title" content="{title}"><meta property="og:description" content="A nevezés 2027. április 11-én nyit.">'
        entries, _ = MATRA.parse(page('7. Tour de Mátra® | 2027. július 2-4.'), MATRA.PAGE)
        known = race(id='HU-3', countryCode='HU', name='Tour de Mátra', sex='M/Ž', date='2026-07-03', enddate='2026-07-05', type='Večdnevna prireditev', place='Gyöngyös')
        new, = published(run(MATRA, entries, [known]))
        self.assertEqual((new['date'], new['enddate'], new['sex'], new['place'], new['status']),
                         ('2027-07-02', '2027-07-04', 'M/Ž', 'Gyöngyös', '2027 dates published on the official website of the organiser.'))
        self.assertEqual(published(run(MATRA, entries, [])), [])  # never a new race
        self.assertEqual(MATRA.parse(page('6. Tour de Mátra® | 2026. július 3-5.'), MATRA.PAGE), ([], []))
        with self.assertRaises(ValueError):
            MATRA.parse(page('Domain for sale'), MATRA.PAGE)


class Sources(unittest.TestCase):
    def test_race_pages_are_not_read_again_as_single_sources(self):
        self.assertEqual(nc.calendar_event_page('https://www.sportstiming.dk/event/20399'), 'DCU')
        self.assertEqual(nc.calendar_event_page('https://stats.thebritishcontinental.co.uk/races/race-1'), 'The British Continental')
        self.assertEqual(nc.covered('https://bringasport.hu/versenynaptar/'), 'MKSZ')
        self.assertEqual(nc.covered('https://tourdematra.hu'), 'Tour de Mátra (organiser)')

    def test_reader_names_are_unique(self):
        names = [reader.name for reader in nc.READERS]
        self.assertEqual(len(names), len(set(names)))


if __name__ == '__main__':
    unittest.main()
