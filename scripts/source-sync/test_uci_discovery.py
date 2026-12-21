import pinned_season  # noqa: F401  (first: sets the season)
import argparse
import contextlib
import hashlib
import html
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run
from core import clean_venue
from uci_discovery import (
    calendar_entries, confirmed_uci_detail, edition_from_uci_calendar,
    matching_2026_edition, women_race_known,
)

OLD = {
    'id':'SI-2026-1','name':'Junior Tour','date':'2026-05-01','enddate':'2026-05-01',
    'countryCode':'SI','country':'Slovenija','sex':'M','type':'Road race','place':'Ljubljana',
    'lat':46.05,'lon':14.51,'precision':'town','duplicate':0,'state':'active',
    'sourceUrl':'https://example.org/old','proofUrl':'','resultUrl':'',
}
CALENDAR_URL = 'https://www.uci.org/competition-details/2027/ROA/98765'

def calendar_event(name='Junior Tour', dates='05 May 2027', country='SLO', continent='EUR', rid='98765'):
    return {
        'name':name,'dates':dates,'country':country,'continentCode':continent,
        'detailsLink':{'url':'/competition-details/2027/ROA/'+rid},
    }

def calendar(events):
    return {'items':[{'items':[{'items':events}]}]}

def details(name='Junior Tour', dates='05 May 2027', category='Men Junior', klass='1.1'):
    categories = category if isinstance(category, (list, tuple)) else [category]
    props = {
        'competitionDetails':{
            'name':name,'dates':dates,'competitionClass':klass+' - Race',
            'venue':'Ljubljana',
        },
        'schedule':{'items':[{'races':[{'category':c} for c in categories]}]},
    }
    return '<div data-component="CompetitionDetailsModule" data-props="' + html.escape(
        json.dumps(props), quote=True) + '"></div>'

class UciDiscovery(unittest.TestCase):
    def test_calendar_requires_2027_europe_and_valid_uci_id(self):
        candidates=calendar_entries(calendar([
            calendar_event(), calendar_event(),
            calendar_event(name='Unlisted Senior',rid='444',continent='AFR'),
            calendar_event(name='Old race',rid='445',dates='05 May 2026'),
            calendar_event(name='Unknown country',rid='446',country='???'),
        ]))
        self.assertEqual(len(candidates),1)
        self.assertEqual(candidates[0]['id'],'uci-2027-98765')

    def test_calendar_rejects_conflicting_details_for_same_id(self):
        candidates=calendar_entries(calendar([
            calendar_event(),calendar_event(dates='06 May 2027')
        ]))
        self.assertEqual(candidates,[])

    def test_detail_checks_name_date_class_and_junior_category(self):
        candidate=calendar_entries(calendar([calendar_event()]))[0]
        self.assertEqual(confirmed_uci_detail(details(),candidate)['date'],'2027-05-05')
        self.assertIsNone(confirmed_uci_detail(details(name='Other Tour'),candidate))
        self.assertIsNone(confirmed_uci_detail(details(dates='06 May 2027'),candidate))
        self.assertIsNone(confirmed_uci_detail(details(category='Men Elite'),candidate))
        self.assertIsNone(confirmed_uci_detail(details(klass='1.2'),candidate))

    def test_venue_keeps_place_names_and_drops_addresses_seats_and_people(self):
        for venue in ['Kuurne','Les Herbiers','Ruy-Montceau','Forte dei Marmi','Grudziądz']:
            self.assertEqual(clean_venue(venue),venue)
        self.assertEqual(clean_venue('Comune di Luni'),'Luni')
        self.assertEqual(clean_venue('  Menin '),'Menin')
        for venue in ['Stasegemsesteenweg 93','Mopertingenstraat','Rue Père Damien 5','Via dei Fiori, 14',
                      'Siège Social','Headquarters of the Course de la Paix Juniors','Cultureel Centrum de Halle',
                      'GILLET Jean-Louis','STABILIMENTO TOP AUTOMAZIONI','"TBC" (à confirmer)','Markt',None]:
            self.assertEqual(clean_venue(venue),'',venue)

    def test_exact_name_and_country_link_to_2026_or_are_left_unlinked(self):
        candidate=calendar_entries(calendar([calendar_event()]))[0]
        self.assertEqual(matching_2026_edition(candidate,[OLD])['id'],OLD['id'])
        self.assertIsNone(matching_2026_edition(candidate,[OLD,{**OLD,'id':'a-second-race'}]))
        self.assertIsNone(matching_2026_edition(candidate,[{**OLD,'sex':'Ž'}]))
        new=edition_from_uci_calendar(candidate,confirmed_uci_detail(details(),candidate),
                                     '2026-11-06T05:00:00Z',linked=OLD)
        self.assertEqual(new['id'],'uci-2027-98765')
        self.assertEqual(new['source2026Id'],OLD['id'])
        self.assertEqual((new['lat'],new['lon']),(46.05,14.51))
        unlinked=edition_from_uci_calendar(candidate,confirmed_uci_detail(details(),candidate),
                                          '2026-11-06T05:00:00Z')
        self.assertEqual(unlinked['source2026Id'],'')
        self.assertIsNone(unlinked['lat'])
        self.assertEqual(unlinked['countryCode'],'SI')

    def test_daily_pipeline_discovers_new_uci_id_and_reuses_it_without_duplicates(self):
        event=calendar_event()
        stored_calendar=calendar([event])
        responses={
            run.CALENDAR:(json.dumps(stored_calendar).encode(),'application/json'),
            OLD['sourceUrl']:(b'<html><body>Old 2026 race</body></html>','text/html'),
            CALENDAR_URL:(details().encode(),'text/html'),
        }
        class FakeFetcher:
            requests = retries = 0
            blocked = {}
            def get(self,url,previous):
                body,kind=responses[url]
                return dict(body=body,contentType=kind,finalUrl=url,
                            redirectedHost=False,httpStatus=200)
        with tempfile.TemporaryDirectory() as tmp:
            args=argparse.Namespace(output=str(Path(tmp)/'out'),fixtures=None,limit=0,workers=1)
            def scan():
                with patch.object(run,'load_races',return_value=[OLD]), patch.object(run,'Fetcher',FakeFetcher),contextlib.redirect_stdout(io.StringIO()):
                    run.run(args)
                folder=Path(tmp)/'out'
                return (json.loads((folder/'overrides.json').read_text()),
                        json.loads((folder/'status.json').read_text()))
            first,status=scan()
            self.assertEqual(len(first['confirmed2027']),1)
            self.assertEqual(first['confirmed2027']['uci-2027-98765']['date'],'2027-05-05')
            self.assertNotIn(OLD['id'],first['races'])
            self.assertEqual(status['calendarNewCandidates2027'],1)
            self.assertEqual(status['calendarVerified2027'],1)
            self.assertEqual(status['updatedRaces'],1)
            second,status=scan()
            self.assertEqual(len(second['confirmed2027']),1)
            self.assertEqual(status['calendarNewCandidates2027'],0)
            self.assertEqual(status['updatedRaces'],0)

    def test_rejected_detail_never_adds_unrelated_event(self):
        self.assertIsNone(confirmed_uci_detail(
            details(name='Unrelated category'),calendar_entries(calendar([calendar_event()]))[0]))

class WomenJuniorCalendar(unittest.TestCase):
    def test_women_junior_entries_details_and_editions(self):
        men=calendar_entries(calendar([calendar_event()]))
        women=calendar_entries(calendar([calendar_event(), calendar_event('Ladies Junior Cup', rid='55555')]),
                               'WJ', {c['id'] for c in men})
        self.assertEqual([c['id'] for c in women], ['uci-2027-55555', 'uci-2027-98765-wj'])
        shared=women[1]
        self.assertIsNone(confirmed_uci_detail(details(), shared))  # a Men Junior schedule only
        detail=confirmed_uci_detail(details(category='Women Junior'), shared)
        self.assertEqual(detail['date'], '2027-05-05')
        women_2026={**OLD, 'id':'SI-2026-1-W', 'sex':'Ž'}
        self.assertEqual(matching_2026_edition(shared, [OLD, women_2026])['id'], 'SI-2026-1-W')
        new=edition_from_uci_calendar(shared, detail, '2026-12-16T05:00:00Z', linked=women_2026)
        self.assertEqual((new['id'], new['sex'], new['source2026Id']), ('uci-2027-98765-wj', 'U19W', 'SI-2026-1-W'))
        self.assertIn('UCI Women Junior calendar', new['status'])

    def test_a_womens_race_a_national_calendar_added_is_not_added_twice(self):
        candidate=calendar_entries(calendar([calendar_event('Danilith Nokere Koerse', '13 Mar 2027', 'BEL')]), 'WJ')[0]
        national={'id':'confirmed-2027-x', 'name':'DANILITH NOKERE KOERSE (O)', 'countryCode':'BE', 'sex':'U19W',
                  'date':'2027-03-13', 'enddate':'2027-03-13', 'duplicate':0}
        self.assertTrue(women_race_known(candidate, [national]))
        self.assertFalse(women_race_known(candidate, [{**national, 'sex':'U19M'}]))
        self.assertFalse(women_race_known(candidate, [{**national, 'date':'2027-03-20', 'enddate':'2027-03-20'}]))
        self.assertFalse(women_race_known(candidate, [{**national, 'name':'Ronde van Kortrijk'}]))

    def test_daily_pipeline_reads_both_junior_calendars(self):
        championship=calendar_event('National Road Championships - Sweden', '24 Jun - 27 Jun 2027', 'SWE', rid='81863')
        members=[{**OLD, 'id':'uci-2027-81863-'+s, 'name':'National Road Championships - Sweden — '+label,
                  'countryCode':'SE', 'sex':sex, 'date':'2027-06-24', 'enddate':'2027-06-27',
                  'sourceUrl':'https://www.uci.org/competition-details/2027/ROA/81863'}
                 for s, sex, label in (('mj', 'U19M', 'Men Junior'), ('wj', 'Ž', 'Women Junior'))]
        nokere={'id':'confirmed-2027-x', 'name':'DANILITH NOKERE KOERSE (O)', 'countryCode':'BE', 'country':'BEL',
                'sex':'U19W', 'date':'2027-03-13', 'enddate':'2027-03-13', 'duplicate':0, 'state':'active',
                'type':'Road race', 'place':'Nokere', 'sourceUrl':'https://cycling.vlaanderen/x', 'proofUrl':'', 'resultUrl':''}
        responses={
            run.CALENDAR:(json.dumps(calendar([calendar_event(), championship])).encode(),'application/json'),
            run.CALENDAR_WJ:(json.dumps(calendar([calendar_event(), championship,
                                                  calendar_event('Danilith Nokere Koerse', '13 Mar 2027', 'BEL', rid='70001')])).encode(),
                             'application/json'),
            OLD['sourceUrl']:(b'<html><body>Old 2026 race</body></html>','text/html'),
            CALENDAR_URL:(details(category=['Men Junior', 'Women Junior']).encode(),'text/html'),
            nokere['sourceUrl']:(b'<html><body>Nokere</body></html>','text/html'),
            members[0]['sourceUrl']:(b'<html><body>Championship</body></html>','text/html'),
        }
        class FakeFetcher:
            requests = retries = 0
            blocked = {}
            def get(self,url,previous):
                body,kind=responses[url]
                return dict(body=body,contentType=kind,finalUrl=url,redirectedHost=False,httpStatus=200)
        with tempfile.TemporaryDirectory() as tmp:
            args=argparse.Namespace(output=str(Path(tmp)/'out'),fixtures=None,limit=0,workers=1)
            with patch.object(run,'load_races',return_value=[OLD, *members, nokere]), patch.object(run,'Fetcher',FakeFetcher), \
                    contextlib.redirect_stdout(io.StringIO()):
                run.run(args)
            folder=Path(tmp)/'out'
            overrides=json.loads((folder/'overrides.json').read_text())
            status=json.loads((folder/'status.json').read_text())
            report=json.loads((folder/'report.json').read_text())
        self.assertEqual(sorted(overrides['confirmed2027']), ['uci-2027-98765', 'uci-2027-98765-wj'])
        self.assertEqual(overrides['confirmed2027']['uci-2027-98765-wj']['sex'], 'U19W')
        self.assertEqual(status['calendarKnownFromNationalCalendar'], 1)
        self.assertTrue(status['calendarChecked'])
        self.assertFalse([r for r in report['review'] if 'uci.org' in r.get('sourceUrl', '')], report['review'])

if __name__=='__main__':
    unittest.main()
