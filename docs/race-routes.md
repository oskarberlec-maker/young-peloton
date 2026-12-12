# Race routes (map + elevation profile)

Every race page has a **Route & elevation profile** section. It shows a route only
when an official GPX has been added; otherwise it says that no verified route has
been published yet and links to the report form (type “Route / GPX”).

## Adding a route

1. Download the GPX that the organiser or federation published (technical guide,
   race website, or their Komoot / Strava / RideWithGPS link). Do not draw routes
   yourself and do not use a rider's recorded ride.
2. Save it as `public/data/routes/<race-id>.gpx`, e.g. `uci-2027-80539.gpx`
   (the race ID is shown at the bottom of each race page).
3. Add an entry to `public/data/routes/index.json`:

```json
{
  "uci-2027-80539": {
    "file": "uci-2027-80539.gpx",
    "edition": 2027,
    "sourceUrl": "https://organiser.example/technical-guide",
    "checkedAt": "2027-02-10",
    "note": "Optional, e.g. Stage 2 or Provisional course"
  }
}
```

- `edition` is the year the GPX belongs to. If it differs from the race's year the
  page warns that this edition's course may differ.
- `sourceUrl` must be `https://` and point to where the organiser published the route.
- Entries with missing or invalid fields are ignored.

## Route links (no GPX)

When the organiser publishes the route only as a road book, technical guide or route
page, add it to `public/data/routes/links.json`:

```json
{ "uci-2027-80206": [{ "url": "https://…/roadbook-2026.pdf", "kind": "roadbook", "edition": 2026 }] }
```

`kind` is `roadbook`, `guide`, `map` or `page`. Links from an earlier edition are shown
with a warning that this year's course may differ. Use only organiser, federation or UCI
sources.

## What is shown

- Map of the course (OpenStreetMap tiles, the same Leaflet copy as the main map), start
  in green, finish in red.
- Distance, elevation gain (noise below 4 m is ignored), highest and lowest point,
  and whether the course is a circuit.
- An elevation profile; moving a finger or the mouse along it shows the same spot on
  the map. A GPX without `<ele>` data shows the map and distance only.
- A link to the source and a GPX download.
