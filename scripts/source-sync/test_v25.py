"""V25: the calendars of the German regional federations (Nordrhein-Westfalen, Sachsen, Mecklenburg-Vorpommern, Niedersachsen)."""
import pinned_season  # noqa: F401  (first: sets the season)
import json
import unittest

import german_regions as gr
import national_calendars as nc
from test_national_calendars import race
from test_v20 import line, published, run

NRW, SRB, MV = gr.GERMAN_REGIONS
NDS = next(reader for reader in nc.READERS if reader.name == 'RSV NDS')

HEADINGS = line(101, (61, 'Datum'), (113, 'Datum bis'), (157, 'Bemerkung'), (331, 'Veranstaltungstitel'), (576, 'Ausrichter'), (710, 'Ort'))


def nrw(*rows):
    """One PDF page with a table row per (date, last day, note, name, place)."""
    words = list(HEADINGS)
    for number, (date, last, note, name, place) in enumerate(rows):
        words += line(111 + 10 * number, (55, date), *([(112, last)] if last else []), *([(157, note)] if note else []),
                      (331, name), (576, 'RC Endspurt'), (710, place))
    return [words]


def german_race(number, name, date, place='X', sexes='MŽ', **extra):
    return [race(f'DE-RADNET-{number}-{sex}', name, date, 'DE', sex, place=place, **extra) for sex in sexes]


def event(number, name, date, description='', category='Termine Radrennsport und CycloCross', city='Glandorf', last=None):
    return {'id': number, 'title': name, 'start_date': f'{date} 00:00:00', 'end_date': f'{last or date} 23:59:59', 'description': description,
            'url': f'https://radsportverband-niedersachsen.de/event/{number}/', 'categories': [{'name': category}], 'venue': {'city': city}}


def tribe(*events):
    return NDS.parse(json.dumps({'events': events, 'total_pages': 1}), NDS.seeds()[0])[0]


def saxony(*rows):
    return SRB.parse('<table>' + ''.join(
        f'<tr data-discipline="{kind}" data-location="{place}"><td class="col-date" data-label="Datum">{date}</td><td data-label="Veranstaltung">'
        f'<a href="https://example.org/">{name}</a></td><td data-label="Ort">{place}</td><td data-label="Status"><span>{status}</span></td></tr>'
        for date, name, place, kind, status in rows) + '</table>', SRB.PAGE)[0]


def mv(*rows):
    return MV.parse('<main>' + ''.join(
        '<div style="width:100%;" class="event-entry-div has-separator"><h5>' + ' bis '.join(f'<time datetime="{day}">x</time>' for day in days.split())
        + f'</h5><h5 class="event-title" ><a href="/veranstaltungen/{300 + n}/2027/x">\n {name} </a></h5><span class="vorschau">{note}</span></div>'
        for n, (days, name, note) in enumerate(rows)) + '</main>', MV.PAGE)[0]


class Words(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(gr.dates('14.03.2027'), ('2027-03-14', '2027-03-14'))
        self.assertEqual(gr.dates('Sa, 27.03.2027 bis So, 28.03.2027'), ('2027-03-27', '2027-03-28'))
        self.assertEqual(gr.dates('2027-06-26 2027-06-27'), ('2027-06-26', '2027-06-27'))
        for text in ('', 'offen', '14.03.2026', '31.02.2027', '20.02.2027 11.04.2027', '28.03.2027 27.03.2027'):
            self.assertIsNone(gr.dates(text), text)

    def test_german_letters(self):
        self.assertEqual(gr.german('Straße im Frühjahr, vorläufig'), 'strasse im fruhjahr, vorlaufig')


class NordrheinWestfalen(unittest.TestCase):
    def test_only_the_calendar_of_this_season(self):
        base = 'https://radsportverband-nrw.de/wp-content/uploads/2026/12/'
        body = (f'<a href="{base}Terminliste-Strasse-2027.pdf">Terminliste</a><a href="{base}Terminkalender-Strasse-2026-V9.pdf">2026</a>'
                f'<a href="{base}Terminkalender-Strasse-2027-V1.pdf">Terminkalender Straße 2027</a>')
        self.assertEqual(NRW.parse(body, NRW.PAGE), ([], [base + 'Terminkalender-Strasse-2027-V1.pdf']))
        self.assertEqual(NRW.parse('<a href="/x.pdf">Terminkalender</a>', NRW.PAGE), ([], []))

    def test_rows(self):
        entries = NRW.parse_words(nrw(
            ('20.02.2027', '11.04.2027', '', 'OWL-Nachwuchs-Cup / Trainingsrennen', 'diverse Orte'),
            ('14.03.2027', '', '', 'Herforder Frühjahrspreis', 'Herford'),
            ('16.05.2027', '17.05.2027', '', '73. Volksbank Giro', 'Köln-Longerich'),
            ('30.05.2027', '', 'Termin bisher nur angelegt', 'Brackweder Radrennen', 'Bielefeld'),
            ('05.06.2027', '', 'abgesagt', 'Rund um Merken', 'Düren')))
        self.assertEqual([(e['name'], e['date'], e['enddate'], e['place'], e['pending'], e['cancelled']) for e in entries], [
            ('Herforder Frühjahrspreis', '2027-03-14', '2027-03-14', 'Herford', False, False),
            ('73. Volksbank Giro', '2027-05-16', '2027-05-17', 'Köln-Longerich', False, False),
            ('Brackweder Radrennen', '2027-05-30', '2027-05-30', 'Bielefeld', True, False),
            ('Rund um Merken', '2027-06-05', '2027-06-05', 'Düren', False, True)])
        self.assertTrue(all(e['sexes'] == {'U19M', 'U19W'} and e['road'] for e in entries))

    def test_the_next_page_keeps_the_columns(self):
        first, second = nrw(('14.03.2027', '', '', 'Herforder Frühjahrspreis', 'Herford')), line(50, (55, '18.09.2027'), (331, 'Campus Rennen'), (710, 'Aachen'))
        self.assertEqual([(e['name'], e['place']) for e in NRW.parse_words([first[0], second])],
                         [('Herforder Frühjahrspreis', 'Herford'), ('Campus Rennen', 'Aachen')])
        self.assertEqual(NRW.parse_words([second]), [])  # no headings: the columns are not known

    def test_continues_confirmed_races_only(self):
        entries = NRW.parse_words(nrw(('14.03.2027', '', '', 'Herforder Frühjahrspreis', 'Herford'), ('20.03.2027', '', '', 'Seniorenpreis von Unna', 'Unna'),
                                      ('30.05.2027', '', 'Termin bisher nur angelegt', 'Brackweder Radrennen', 'Bielefeld')))
        known = german_race(1, '12. Herforder Frühjahrspreis', '2026-03-15', 'Herford') + german_race(2, 'Brackweder Radrennen', '2026-05-31', 'Bielefeld')
        out = run(NRW, entries, known)
        self.assertEqual([(r['name'], r['sex'], r['date'], r['source2026Id']) for r in published(out)],
                         [('Herforder Frühjahrspreis', sex, '2027-03-14', f'DE-RADNET-1-{sex}') for sex in ('M', 'Ž')])
        self.assertEqual({r['status'] for r in published(out)}, {'2027 dates published in the official calendar of the regional federation.'})
        self.assertEqual(out['review'], [])
        again = run(NRW, entries, known + published(out))
        self.assertEqual((published(again), again['review'], again['proposed']), ([], [], []))


class MovedInTown(unittest.TestCase):
    """A calendar without categories moves a race more than six weeks only within its town."""
    NAME = 'Großer Preis der Stadt Troisdorf'

    def moved(self, reader, place, known_place):
        entries = [reader.row(('2027-07-10', '2027-07-10'), self.NAME, place)]
        entries = reader.number_rows(entries)
        return [r['date'] for r in published(run(reader, entries, german_race(3, self.NAME, '2026-09-19', known_place, 'M')))]

    def test_same_town(self):
        self.assertEqual(self.moved(NRW, 'Troisdorf', 'Troisdorf'), ['2027-07-10'])
        self.assertEqual(self.moved(NRW, 'Troisdorf-Spich', 'Troisdorf'), ['2027-07-10'])

    def test_another_or_unknown_town(self):
        for place, known_place in (('Siegburg', 'Troisdorf'), ('', 'Troisdorf'), ('Troisdorf', '')):
            self.assertEqual(self.moved(NRW, place, known_place), [], (place, known_place))

    def test_other_calendars_without_categories_stay_within_six_weeks(self):
        self.assertFalse([r.name for r in nc.READERS if getattr(r, 'moves_in_town', False) and r not in gr.GERMAN_REGIONS])


class Sachsen(unittest.TestCase):
    ROWS = (('So, 03.01.2027', 'Neujahrescross', 'Elsnig / Neiden', 'Cross', 'Ausgeschrieben'),
            ('Sa, 08.05.2027', 'Rund um den Sachsenring', 'Hohenstein-Ernstthal', 'Straße', 'Vorläufiger Termin'),
            ('So, 09.05.2027', '20. Bergfahren am Czorneboh', 'Cunewalde', 'Straße', 'Ausgeschrieben'),
            ('So, 16.05.2027', 'Preis von Riesa', 'Riesa', 'Straße', 'Abgesagt'), ('So, 23.05.2027', 'Preis von Pirna', 'Pirna', 'Straße', ''))

    def test_only_announced_dates_count(self):
        self.assertEqual([(e['name'], e['road'], e['pending'], e['cancelled']) for e in saxony(*self.ROWS)], [
            ('Neujahrescross', False, False, False), ('Rund um den Sachsenring', True, True, False),
            ('20. Bergfahren am Czorneboh', True, False, False), ('Preis von Riesa', True, False, True), ('Preis von Pirna', True, True, False)])
        known = german_race(4, '64. Rund um den Sachsenring', '2026-05-09') + german_race(5, '19. Bergzeitfahren Czorneboh', '2026-05-10')
        self.assertEqual({(r['name'], r['date']) for r in published(run(SRB, saxony(*self.ROWS), known))}, {('20. Bergfahren am Czorneboh', '2027-05-09')})

    def test_changed_page_is_an_error(self):
        with self.assertRaises(ValueError):
            SRB.parse('<p>Wartung</p>', SRB.PAGE)


class Mecklenburg(unittest.TestCase):
    def test_kinds_of_events(self):
        entries = mv(('2027-01-09 2027-01-10', 'DM Cyclocross', 'Frauen, Männer, U15–U19 und Masters.'),
                     ('2027-05-01', '6. Großer Preis der Stadtwerke Greifswald', ''), ('2027-06-12 2027-06-13', 'DM Straße Masters', ''),
                     ('2027-07-03', 'Preis von Wismar', 'Voraussichtlich in Wismar'), ('2027-01-01 2027-12-31', 'Jahreswertung', ''))
        self.assertEqual([(e['name'], e['eventId'], e['date'], e['enddate'], e['road'], e['pending']) for e in entries], [
            ('DM Cyclocross', '300', '2027-01-09', '2027-01-10', False, False),
            ('6. Großer Preis der Stadtwerke Greifswald', '301', '2027-05-01', '2027-05-01', True, False),
            ('DM Straße Masters', '302', '2027-06-12', '2027-06-13', True, False), ('Preis von Wismar', '303', '2027-07-03', '2027-07-03', True, True)])

    def test_national_championship(self):
        entries = mv(('2027-06-26 2027-06-27', 'DM Straße und Bundessichtung U17', ''), ('2027-06-12 2027-06-13', 'DM Straße Masters', ''))
        known = german_race(6, 'National Road Championships - Germany', '2026-06-26', 'Bad Dürrheim', lat=48.0, lon=8.5, precision='town')
        out = published(run(MV, entries, known))
        self.assertEqual([(r['name'], r['date'], r['enddate'], r['type'], r['place'], r['lat']) for r in out],
                         [('Deutsche Meisterschaft Straße', '2027-06-26', '2027-06-27', 'Road race', '', None)] * 2)
        self.assertEqual({r['status'] for r in out}, {'National championship: 2027 dates of the whole event published in the official calendar of '
                                                      'the regional federation; the day of the junior race is not published yet.'})

    def test_a_race_without_a_place_keeps_the_last_one(self):
        known = german_race(7, '5. Großer Preis der Stadtwerke Greifswald', '2026-05-01', 'Greifswald')
        out = published(run(MV, mv(('2027-05-01', '6. Großer Preis der Stadtwerke Greifswald', '')), known))
        self.assertEqual([r['place'] for r in out], ['Greifswald'] * 2)

    def test_two_grand_prix_on_one_day_are_two_races(self):
        neuss = german_race(8, 'Großer Preis der Sparkasse Neuss', '2027-05-01', 'Kaarst-Büttgen')
        known = german_race(7, '5. Großer Preis der Stadtwerke Greifswald', '2026-05-01', 'Greifswald')
        out = run(MV, mv(('2027-05-01', '6. Großer Preis der Stadtwerke Greifswald', '')), known + neuss)
        self.assertEqual((len(published(out)), out['review']), (2, []))


class Niedersachsen(unittest.TestCase):
    def test_dates_not_approved_and_other_disciplines(self):
        entries = tribe(event(1, '3. Volksbank Giro Glandorf', '2027-04-17'),
                        event(2, 'Rund um Celle', '2027-05-08', '<p>vorbehaltlich Zustimmung FK Rennsport/MTB</p>'),
                        event(3, 'Vechtaer Querfeldeinrennen', '2027-01-03'), event(4, 'Heide Gravel', '2027-04-24'),
                        event(5, 'Abgesagt: Preis von Uelzen', '2027-06-05'), event(6, 'Verbandstag', '2027-03-13', category='Sitzungen'))
        self.assertEqual([(e['eventId'], e['road'], e['pending'], e['cancelled']) for e in entries],
                         [('1', True, False, False), ('2', True, True, False), ('3', False, False, False), ('4', False, False, False),
                          ('5', True, False, True), ('6', False, False, False)])
        known = german_race(9, '2. Volksbank Giro Glandorf 2026 - Das Straßenrennen', '2026-04-18', 'Glandorf') + german_race(10, 'Rund um Celle', '2026-05-09')
        self.assertEqual([(r['name'], r['source2026Id']) for r in published(run(NDS, entries, known))],
                         [('3. Volksbank Giro Glandorf', f'DE-RADNET-9-{sex}') for sex in ('M', 'Ž')])


class NameKeys(unittest.TestCase):
    def test_one_race_under_two_names(self):
        for a, b in (('NRW-Meisterschaft Straße', 'LV-Meisterschaft Straße / NRW'),
                     ('Werner Poco Frühjahrs Cup 2027', 'POCO Opening Weekend- Werner Frühjahrs Cup'),
                     ('Deutsche Meisterschaft Straße', 'National Road Championships - Germany'),
                     ('Kometen Schmitter Nacht von Hürth', 'Schmitter Nacht von Hürth'),
                     ('Rund am Trelder Berg und Kleiner Preis von Buchholz', 'Rund am Trelder Berg und 27. Kleiner Preis von Buchholz')):
            self.assertEqual(nc.race_key('DE', a), nc.race_key('DE', b))

    def test_different_races(self):
        for a, b in (('Werner Poco Frühjahrs Cup 2027', 'Olfener POCO Frühjahrs Cup'),
                     ('Deutsche Meisterschaft Straße', 'NRW-Meisterschaft Straße'),
                     ('Deutsche Meisterschaft Straße', 'Deutsche Meisterschaft Bahn'),
                     ('Großer Preis der Sparkasse Neuss', 'Großer Preis der Stadtwerke Greifswald')):
            self.assertNotEqual(nc.race_key('DE', a), nc.race_key('DE', b))


if __name__ == '__main__':
    unittest.main()
