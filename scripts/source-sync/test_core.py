import pinned_season  # noqa: F401  (first: sets the season)
import copy
import json
import unittest
from core import Page, extract, validate, changes_from_previous, uci_dates, canonical
from federation_calendar import has_2027_dates

RACE = {'id':'uci-2027-81168','date':'2027-05-06','enddate':'2027-05-09','name':'Course de la Paix Juniors','place':'Old venue','state':'active'}


def uci_page(date='06 May - 09 May 2027', category='Men Junior', klass='2.Ncup'):
    import html
    props = {'competitionDetails': {'name': RACE['name'], 'dates':date,'venue':'New venue','competitionClass':klass+' - Stages'}, 'schedule':{'items':[{'races':[{'category':category}]}]}}
    return '<div data-component="CompetitionDetailsModule" data-props="'+html.escape(json.dumps(props),quote=True)+'"></div>'


class Rules(unittest.TestCase):
    def test_dates_cross_month(self):
        self.assertEqual(uci_dates('29 Jul - 01 Aug 2027'), ('2027-07-29','2027-08-01'))

    def test_uci_identity_category_and_class(self):
        result = extract(uci_page(), 'text/html', RACE, 'https://www.uci.org/competition-details/2027/ROA/81168')
        self.assertEqual(result['fields']['uciClass'],'2.Ncup')
        self.assertEqual(result['fields']['date'],'2027-05-06')
        with self.assertRaises(ValueError):
            extract(uci_page(category='Men Elite'), 'text/html', RACE, 'https://www.uci.org/competition-details/2027/ROA/81168')

    def test_uci_venue_never_replaces_a_reviewed_place(self):
        url = 'https://www.uci.org/competition-details/2027/ROA/81168'
        self.assertNotIn('place', extract(uci_page(), 'text/html', RACE, url)['fields'])
        self.assertEqual(extract(uci_page(), 'text/html', {**RACE,'place':''}, url)['fields']['place'], 'New venue')

    def test_championship_envelope_never_rewrites_junior_race_days(self):
        race = {**RACE,'id':'uci-2027-81391-mj'}
        self.assertIsNone(extract(uci_page(klass='CC'), 'text/html', race, 'https://www.uci.org/competition-details/2027/ROA/81391'))

    def test_national_championship_envelope_is_left_to_the_calendar_check(self):
        url = 'https://www.uci.org/competition-details/2027/ROA/81863'
        for sex in ('U19M', 'Ž'):
            race = {**RACE, 'id': 'uci-2027-81863-' + ('mj' if sex == 'U19M' else 'wj'), 'sex': sex}
            self.assertIsNone(extract(uci_page(klass='CN', category='Men Elite'), 'text/html', race, url))

    def test_women_junior_records_need_the_women_junior_category(self):
        url = 'https://www.uci.org/competition-details/2027/ROA/81168'
        women = {**RACE, 'id': 'uci-2027-81168-wj', 'sex': 'U19W'}
        self.assertEqual(extract(uci_page(category='Women Junior'), 'text/html', women, url)['fields']['date'], '2027-05-06')
        with self.assertRaises(ValueError):
            extract(uci_page(category='Men Junior'), 'text/html', women, url)
        with self.assertRaises(ValueError):
            extract(uci_page(category='Women Junior'), 'text/html', RACE, url)

    def test_a_page_without_a_schedule_keeps_its_calendar_dates(self):
        import html
        url = 'https://www.uci.org/competition-details/2027/ROA/80180'
        props = {'competitionDetails': {'name': RACE['name'], 'dates': '06 May - 09 May 2027', 'venue': '',
                                        'competitionClass': '2.1 - Stages'}, 'schedule': {'items': []}}
        page = '<div data-component="CompetitionDetailsModule" data-props="' + html.escape(json.dumps(props), quote=True) + '"></div>'
        women = {**RACE, 'id': 'uci-2027-80180', 'sex': 'U19W'}
        self.assertEqual(extract(page, 'text/html', women, url)['fields']['date'], '2027-05-06')

    def test_upcoming_events_sidebar_is_not_race_date_evidence(self):
        sidebar = ('<ul><li><div class="callendar-item"><span>03.01.2027</span><p><a href="/k/1">CX</a></p>'
                   '<button><span></span></button></div><div class="callendar-details"><div class="well">x</div></div></li></ul>')
        page = '<h1>Tour</h1><div class="box"><div>Data:</div><div>{}</div></div>' + sidebar
        self.assertFalse(has_2027_dates(Page(page.format('2026-06-11 - 2026-06-14'))))
        self.assertTrue(has_2027_dates(Page(page.format('2027-06-10 - 2027-06-13'))))
        self.assertTrue(has_2027_dates(Page(sidebar + page.format('2027-06-10'))))

    def test_other_events_list_is_not_race_date_evidence(self):
        page = ('<h1>Şose velosipedi üzrə ölkə çempionatı</h1><p>29 iyun 2026 - 30 iyun 2026</p>'
                '<h3>Digər tədbirlər</h3><div><a href="/x">Kubok</a><span>12 aprel 2027</span></div>')
        self.assertFalse(has_2027_dates(Page(page)))
        self.assertTrue(has_2027_dates(Page(page.replace('29 iyun 2026', '29 iyun 2027'))))

    def test_national_program_not_used_as_individual_date(self):
        race = {**RACE,'id':'AL-NC-20-M'}
        self.assertIsNone(extract(uci_page(), 'text/html', race, 'https://www.uci.org/competition-details/2026/ROA/78504'))

    def test_first_read_baseline_is_not_a_change(self):
        self.assertEqual(changes_from_previous(None, {'date':'2027-05-08'}, RACE), {})

    def test_date_pair_changes_together(self):
        previous={'date':'2027-05-06','enddate':'2027-05-09'}
        current={'date':'2027-05-07','enddate':'2027-05-09'}
        self.assertEqual(changes_from_previous(previous,current,RACE),current)

    def test_year_and_range_guards(self):
        for fields in [{'date':'2028-05-06'}, {'date':'2027-05-12'}, {'date':'2027-02-30'}]:
            with self.assertRaises(ValueError):validate(fields,RACE)

    def test_untrusted_fields_rejected(self):
        for fields in [{'id':'replacement'}, {'name':'<script>bad</script>'}, {'liveLevel':'WorldTour'}, {'state':'deleted'}]:
            with self.assertRaises(ValueError):validate(fields,RACE)

    def test_missing_end_does_not_shorten_multiday(self):
        event={'@type':'SportsEvent','name':RACE['name'],'startDate':'2027-05-07'}
        result=extract('<script type="application/ld+json">'+json.dumps(event)+'</script>', 'text/html', RACE, 'https://example.org/race')
        self.assertNotIn('enddate',result['fields'])

    def test_ambiguous_event_is_not_selected(self):
        event={'@type':'SportsEvent','name':RACE['name'],'startDate':'2027-05-06'}
        html='<script type="application/ld+json">'+json.dumps([event,event])+'</script>'
        self.assertIsNone(extract(html,'text/html',RACE,'https://example.org/race'))

    def test_pdf_and_html_noise_do_not_propose_fields(self):
        self.assertIsNone(extract('2027-05-10','application/pdf',RACE,'https://example.org/a.pdf'))
        self.assertIsNone(extract('<p>Copyright 2027. Today 10 May 2027</p>','text/html',RACE,'https://example.org/'))

    def test_ffc_explicit_regional_class(self):
        text="<p>N° d'épreuve</p><p>C123</p><p>Saison</p><p>2026</p><p>vendredi 06 février 2026</p><p>Durée</p><p>1 jour</p><p>Type de compétition</p><p>Régional</p>"
        race={**RACE,'id':'FR-FFC-C123','date':'2026-02-06','enddate':'2026-02-06'}
        result=extract(text,'text/html',race,'https://competitions.ffc.fr/resultats/resultat/2026/C123/race/')
        self.assertEqual(result['fields']['date'],'2026-02-06')
        self.assertEqual(result['fields']['liveLevel'],'regional')

    def test_deduplicates_fragments_but_keeps_query_identifiers(self):
        self.assertEqual(canonical('https://example.org/race?id=1#results'),'https://example.org/race?id=1')
        self.assertNotEqual(canonical('https://example.org/race?id=1'),canonical('https://example.org/race?id=2'))

if __name__=='__main__':unittest.main()
