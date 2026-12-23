# Young Peloton

Young Peloton helps European junior road cyclists, coaches and clubs discover U19 cycling events.

**Website:** https://www.youngpeloton.eu/

## Features
- Browse and search sourced race records by country, category, verification status, race type and date range.
- Explore approximate race locations on the Europe map.
- Save a shortlist in the browser, share direct race links and export filtered events to CSV.
- Follow links to original race calendars, eligibility evidence and results when available.
- Every race shows confirmation labels: U19 eligibility (confirmed / conditional / needs review / not confirmed) and where the date comes from (UCI calendar, official source verified by the daily check, archived listing, or provisional). Open races, where U19 riders start together with other categories and every licensed rider can enter, carry an extra “Open race · all categories” label.
- The calendar of the current season is rendered on the server, so the first page view and search engines see the full list.
- Interface in English, Slovenian, Italian, German and French (`?lang=sl|it|de|fr`): all labels, race data descriptions, country entry rules and help texts are translated; the chosen language is kept on internal links. Race names stay in their published language and are only shown in a uniform style (names published in capitals are converted to title case).

## Data limitations
The 2026 season has ended; its archive is the source snapshot of October 22, 2026. Races of later seasons come from the official UCI men and women junior calendars and from dates verified by the daily source sync. A new season starts by itself: the daily sync reads it from 1 November and the calendar opens with it from 1 December. Being listed does not guarantee U19 eligibility, exact venue, that a race took place, or that a cancellation has been updated. Map positions are approximate settlement, area or country centres, not race start coordinates. Confirm all dates, registrations and eligibility with the organizer.

Saved races are stored in the current browser only, not synced to an account.

## Development
Requires Node.js and npm.

```bash
npm install
npm run dev
npm run build
npm run lint
npm test
```

React, TypeScript, TanStack Start/Router, Tailwind CSS and Leaflet. Race pages are server-rendered with their own title, description and schema.org event data. Data is stored under `public/data/2026/`, with a manifest and 54 chunks.

## Corrections
[Report incorrect race information](https://github.com/oskarberlec-maker/young-peloton/issues/new), ideally with the event name and an official source URL.
