## National calendars and source cleanup (6 December 2026)

**Why.** Almost every stored link belongs to one 2026 occurrence: result lists,
start lists and PDFs, timing pages, social media posts, and federation event
records whose ID is issued per season (FFC `/2026/`, FCI `raceid`, KNWU
`/calendar/races/<id>`, RFEC `smartweb/inscripciones/prueba/<id>`, British
Cycling and CTT event IDs, …). The 2027 edition of such a race gets a new record
that no stored link points to, so these links can never confirm a 2027 date.
Of 14,387 registered sources, 13,215 were of this kind.

**Source cleanup** (`relevance.py`). Before scheduling, the registry drops links
classified as `results_page`, `document`, `timing_results`, `social_media`,
`file_sharing`, `past_season_record` or `past_season_calendar`. Protection
always wins: a link tied to a 2027 race, carrying 2027 in its address,
discovered from a 2027 page, used as a calendar seed, or with any recorded
2027 evidence (observations, 2027 dates, FFC/UCI detail, a PDF mentioning
2027) stays monitored. Dropped links also leave `state.json`, and parked hosts
without monitored links stop appearing in review. `status.json` reports
`droppedSources` and `sourceCleanup` (by reason and host); `report.json` has
samples. The race pages still show every archived link.

**National calendars** (`national_calendars.py`). Each run reads the whole 2027
calendar of:

| Federation | Calendar | Junior evidence |
| --- | --- | --- |
| FCI (IT) | monthly road search `ricerca-gare/?site=strada_it&anno2=2027`, all pages; event page for stage-race end dates and cancellations | class `(1.14)`/`(2.14)` Juniores, `(1.16)` Donne Juniores, UCI `MJ`/`WJ` |
| RFEC (ES) | season page `smartweb/seccion/calendario/rfec/2027` | discipline Carretera, categories `Junior` / `Junior fem.` |
| Cycling Vlaanderen (BE) | `races.json` for 2027 (the data behind the public kalender); requests not yet approved are ignored | categories `1.14*`, `2.14*`, `MJ*` / `1.16`, `1.16J`, `WJ*` |
| KNWU (NL) | Foys platform API behind mijn.knwu.nl (`cycling/public-api/v1/races`, junior road categories, newest first; federation ID from the public app configuration); only Approved/Scheduled races, one entry per event and sex | categories U18/U19 (1e/2e jaars Junior), Men/Women Junior 17/18 |

An entry matches a known race only by country, sex (from the junior category)
and the official name without edition numbers, years and junior labels
("59° COPPA BELRICETTO" = "60° COPPA BELRICETTO"; "DIA 1" ≠ "DIA 2"), and only
within six weeks of the previous edition's anniversary. Then:

- an existing 2027 edition gets the calendar dates as independent evidence;
  conflicting official dates go to review and existing dates are kept. A
  differing date of a non-UCI edition is proposed as an update;
- a known 2026 race gets a `confirmed-2027-*` edition with the federation ID
  (`IT-FCI-…`, `ES-RFEC-…`, `BE-CYCLING-VLAANDEREN-…`), except for UCI classes
  (left to the UCI calendar reader), entries without a known end date, and
  entries that might duplicate another 2027 race on the same day (review);
- several matching races are an `identity_conflict` review item;
- junior road races not in Young Peloton are listed in
  `report.json` → `nationalCalendarUnmatched`, never added automatically.

A reader that adds more than 150 editions at once is stopped by a circuit
breaker, and a calendar that suddenly returns no events after a full one is
reported as `unsupported_or_changed`. First live read (6 December 2026):
FCI 42 junior road entries, RFEC 94, Cycling Vlaanderen 13 → 65 new 2027
editions, 18 confirmations of existing ones, 2 ambiguous review items.

KNWU names are "<event> — <race>"; only the event part is matched, and several
classes of one event on the same day count as one event. On 6 December 2026
KNWU listed 146 junior road races for 2027, none approved yet; with approval
about 77 would match known races.

Not yet covered: rad-net (DE) and British Cycling deny automated access.

---

## Verified ID reconciliation and auditable failures (9 November 2026)

The original generated legacy source catalogue uses `xl-*` row IDs, not the
actual race IDs in the 2026 archive. It is no longer safe to treat those IDs
as current races. The scanner now resolves each legacy entry only when its
**official source URL** points to exactly one active, non-duplicate 2026 race.
Shared federation/calendar links and unmatched rows remain **read-only
monitored links**, not authorities for race date or eligibility updates.
The original 28,975 Excel source rows already use actual race IDs and retain
all unique ID-to-URL associations.

The app build now generates 16 compact per-ID source-link indexes at
`/data/2026/source-links-N.json`; the race detail page loads just one index
rather than bundling the >2 MiB legacy `xl-*` source file. A small, conservative
`/data/2027/edition-links.json` links a 2027 UCI competition to a 2026 race
only when the normalized **full name, country, and Men Junior category** match
exactly one non-merged archived 2026 race. The Saved page shows 2027 dates
when that association is verified. Similar names and ambiguous identities
are never auto-merged.

The public daily `status.json` includes `legacyIdsMapped`,
`legacyIdsUnmapped`, `legacyAmbiguousIds`, `reviewCategories`,
`topReviewHosts`, and `topErrorHosts`. Full `report.json` entries also carry
a `category` and `host` (403, 429, missing page, timeout, oversized document,
identity conflict, unparsed source, etc.). The scanner **still checks each
distinct URL only once per run**, with every race association preserved.
Unsupported pages, access failures and ambiguous IDs never become guessed
2027 dates. 2026 archive data is immutable.

---

## Complete Excel result sources (9 November 2026)

The `Viri izidov` worksheet in the user's `Evropa_U19_2026_vse_dirke_in_podatki.xlsx`
contains **28,975** ID–source rows. The immutable compressed import at
`scripts/source-sync/data/excel-result-sources-2026.json.gz` contains
**28,944 unique ID–URL pairs, 9,926 race IDs and 10,327 distinct URL strings**.
Each source is retained under every applicable race ID. The daily crawler
merges these links with its pre-existing archive catalogue, then canonicalizes
and checks **each distinct HTTP(S) resource at most once per run**, even if many
race IDs reference it. Unsupported link types, PDFs and broad result indices
are still monitored but cannot assert a 2027 edition unless a supported parser
matches an unambiguous race identity.

Original race IDs that were archived, merged, or not published are preserved
as read-only source associations; they **cannot trigger speculative data changes**.
The daily `status.json` exposes `excelSourceRows`, `excelUniquePairs`,
`excelRaceIds`, `excelUnmappedRaceIds`, `catalogueLinks` and
`totalSources`. The 28,975 rows are **not** 28,975 distinct websites.

---

## 2027 ID-based discovery (6 November 2026)

Every scheduled scan still checks all stored source/proof/result links for changes, and known official event records are checked for explicit 2027 dates. In addition, the scan now enumerates **every European Men Junior road competition ID** from the official UCI 2027 MJ calendar, including races that were **not listed in the 2026 archive**. For each new UCI competition ID it downloads the linked detail page and only publishes when the name, 2027 dates, competition class and category evidence agree with the calendar. Unrelated events, unsupported classes, contradictory dates and missing detail data are held for review. URL year alone is never proof.

Existing 2027 UCI IDs receive confirmed date corrections from the same authoritative calendar + detail pair. New UCI IDs are stable entries in `overrides.json.confirmed2027`; when name, country and junior category match exactly one archived 2026 race, its ID and approximate coordinates are carried forward. Otherwise the new race still appears under **2027** with a country-level **amber map marker**, not a guessed precise start location. The 2026 archive remains unchanged. All published editions are de-duplicated against existing UCI records and previously confirmed 2027 editions.

The public `status.json` also exposes `calendarCandidates2027`, `calendarVerified2027` and `calendarNewCandidates2027`. All updates remain transparent in `history.json`. Only sources with an unambiguous event identity and explicit 2027 confirmation are auto-published; unsupported websites/PDFs still require additional readers or manual verification.

---

## 2027 date-confirmation scope (1 November 2026)

The daily job now seeks explicit **2027 dates of known races only**. It keeps all 2026 archive records and previously published overrides intact. It changes only the date pair for an existing 2027 edition; new confirmed editions are stored separately in `overrides.json.confirmed2027` and loaded by the 2027 list, map and detail pages.

The supported federation/Schema.org readers check existing primary source URLs for an explicit 2027 date. The public UCI 2027 MJ calendar also locates new detail URLs for known names and countries. A UCI detail must confirm Men Junior and a supported junior class; championship-wide envelopes are not treated as junior race dates. No new unrelated races are discovered. Unsupported pages, PDFs, changed URLs outside the UCI calendar and ambiguous identities still need a reader or review. An unavailable source does not delete records or erase dates.

Dates are never inferred from 2026 or from the year in a URL. One-day dates may supply the end date only for a known one-day event. Names/country/category identities prevent duplicate editions. New non-UCI editions have an unverified 2027 level; a date confirmation alone does not establish classification. Existing approximate map locations carry over as requested, not as confirmed start coordinates.

The first confirmed read can establish a 2027 date; subsequent changes update the same edition and audit history. Reader version 2 forces a fresh fetch after this upgrade rather than reusing old 304 baselines. The existing 04:17 UTC daily GitHub Actions schedule and data-only publishing branch are retained.

---

# Daily official-source monitoring

The `Daily race source sync` workflow runs at **04:17 UTC daily** (05:17 Ljubljana in winter, 06:17 in summer), on relevant main-branch code changes, and manually from Actions. GitHub schedules are best-effort, not a precise-time SLA. The calendar displays an overdue warning after 48 hours without a published report. GitHub can disable schedules on public repositories after 60 days without activity; monitor the report timestamp and re-enable the workflow if necessary.

## Coverage and behavior

The crawler builds its inventory each run from all `sourceUrl`, `proofUrl`, and `resultUrl` values in the current 2026 archive and 2027 UCI dataset. Fragment-only variants are deduplicated, but event-identifying query parameters are preserved. Initial inventory: **9,188 distinct URLs**. There is no automatic discovery of every external website or newly announced race.

All registered URLs are attempted daily. A successful HTTP response means the resource was reached, not necessarily that its race data was understood. PDFs, JavaScript-only shells, and unsupported HTML can be change-detected but **cannot yet be automatically corrected**. The report explicitly separates reachable resources from supported structured sources. Primary source links can confirm exact 2027 editions. Result and eligibility links can also confirm an edition, but **only** when their HTML contains one unambiguous Schema.org Event for the same named race and an explicit 2027 date; generic result lists and prose mentions cannot drive corrections.

Supported readers:

- UCI competition detail properties for the 69 imported 2027 MJ events: name, exact dates, venue, UCI class/rank. Exact category, stable competition URL, known class and same season are required. Multi-category 2026 championship envelopes are not applied to individual races.
- FFC records: stable event number, explicitly labelled one-day dates and regional/national classification.
- FCI records: stable race ID, explicitly labelled single-day dates, venue, known race type, regional/national classification, and explicit cancellation.
- Schema.org Event/SportsEvent: one unambiguous exact-name, same-season event; explicit date(s), location and cancellation. No arbitrary date extraction from prose.

The first readable snapshot establishes a baseline. A later verified change to a supported field is applied automatically, without per-change user approval. Missing values, classification outside the known mapping, category changes, renamed unmatched events, conflicting dates, redirects to a different resource, HTTP errors, and parsing failures preserve existing data and are flagged. Disappearance does not mean cancellation. The circuit breakers hold unusually large changes for review. Changing a venue clears obsolete map coordinates rather than inventing new ones.

This implementation does **not** claim universal semantic understanding of every page, PDF, or federation API. Adding another federation means implementing and testing another reader in `scripts/source-sync/core.py`, using real source examples and stable event identity. Never map a broad calendar or competition envelope onto individual subevents merely because their names look similar.

## Storage and publication

No additional API keys, paid AI services, or database credentials are required. The workflow uses its repository-scoped `GITHUB_TOKEN`, with `contents: write`, only during restore and publication. The crawler itself receives no publishing token.

Snapshots are atomically committed to the public **`race-source-data`** branch:

- `overrides.json`: verified corrections by stable race ID.
- `status.json`: small public run/coverage summary.
- `report.json`: detailed source errors and review items.
- `history.json`: before/after values, race IDs, timestamps and source evidence.
- `state.json`: hashes, HTTP validators and prior parsed observations; no page bodies or credentials.

The app reads the corrections independently of deployments. The bundled archive remains a fallback, with its checksum validation unchanged. Browser-local cached corrections protect against a temporary feed outage. Corrections are strictly allowlisted and cannot modify IDs, URLs, eligibility, or executable content. Source updates re-sort the calendar by date. The data branch is separate from main, so the daily commit does not trigger an application rebuild.

Publishing requires a complete scan attempt and the expected previous data-branch head; it never force-pushes. Source errors are reported and do not prevent safe independent changes from other sources. A complete attempt is not the same as every source succeeding. An interrupted run does not replace the last published snapshot. Error details and coverage are available in the Actions artifact and report.

## Operation and recovery

- Actions → Daily race source sync → Run workflow runs a full live check.
- `python -m unittest discover -s scripts/source-sync -p 'test_*.py' -v` tests readers and the full baseline/change/repeat/failure pipeline without network access.
- `python scripts/source-sync/run.py --limit 10 --output /tmp/source-smoke` performs a limited smoke check. Limited/fixture runs cannot be published.
- The worker caps response bodies, limits each host to one request per second, bounds request time, defers a rate-limited host, rejects private-network URLs, and does not interpret page instructions or execute scripts.
- A reviewed rollback is a new data-branch commit adjusting/removing the affected override and restoring its prior observation in state.json. Keep the audit record and do not rewrite pushed history. A corrected reader can then re-evaluate the source on the next run.
- Disable the workflow in GitHub Actions to pause checking. Existing verified corrections continue to be served.

GitHub documentation: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
# Reader version 3: reliable 2027 monitoring

The scanner still runs on the existing daily schedule and preserves the 2026 archive. It now:

- Reuses a single parsed page for every race associated with that source.
- Gives explicit 2027 URLs and known 2027 editions priority. It follows at most three explicit, same-origin 2027 links from a known race page, with a budget of 200 new URLs per run and one discovery hop. URLs are never guessed by replacing the year. Discovered URLs and their parent race associations persist in `state.json` and are revisited on future runs even when the parent returns HTTP 304.
- Accepts a changed federation ID on a discovered edition page only when the exact known race heading and explicit 2027 dates are verified. FFC also requires the explicit 2027 season. Other structured event readers retain their identity/date validation.
- Retries timeouts and selected transient HTTP errors at most twice. It never retries HTTP 403, 404 or 429. Three consecutive 403 responses from a host defer its remaining URLs for that run; a 429 stops requests to that host immediately. Long/date-based `Retry-After` pauses are recorded and persist across runs. No access-control bypass is attempted.
- Compares all current supported date evidence, including sources that confirm the existing date and cached 304 observations. Conflicting date pairs block an update or a new edition and are recorded with their evidence. Resolving a conflict is re-evaluated even if one source remains unchanged.
- Separates historical 2026 page changes from 2027 review issues. Previously observed 2027 evidence disappearing remains an issue on later runs; it is never silently treated as an irrelevant archive page or a race cancellation.

Reports include the start and finish times, duration, HTTP request/retry counts, unchanged responses, historical sources, discovered 2027 pages, date conflicts, real errors and deferred sources. `complete` means every registered URL has an accounted outcome, not that every URL was successfully fetched. `successful + errors + deferred == attempted`; deferred URLs are never counted as successful reads. `needsReview` excludes temporary host deferrals, while `report.json` preserves those individual outcomes and `deferredHosts` explains the host-level decisions.

New fields are optional in the website reader, so the last version-2 report remains readable until a version-3 full scan finishes. The existing publication rule still rejects fixture and limited scans. All checked dates still need a supported source with an exact race identity and an explicit 2027 date range; PDFs and unsupported page layouts remain review-only.

## Reader version 4: bounded discovery and evidence review

This incremental update retains v3 transport, reconciliation, budgets and publication.
At implementation time the latest published snapshot was still the 11 November
05:10 UTC pre-v3 report; its coverage figures cannot measure v3's effectiveness.

- Same-origin discovery accepts explicit 2027 anchor text even without a year in
  the destination URL, and exact race-name links on an explicitly 2027 calendar.
  Generic navigation, guessed URLs, cross-origin discovery and additional hops
  remain excluded. Linked destinations now require junior category and country
  evidence as well as the existing exact identity and explicit date checks.
- Existing JSON-LD readers also traverse ItemList/item and subEvent/event wrappers.
  Calendar events with separate event URLs require exact name/year, country and
  junior category evidence. FFC/FCI can fall back to this existing reader.
- Legacy aliases retain their original associations. A unique stable FFC, FCI
  or KNWU event ID can reconcile URL display/query variants with an active
  same-country archived event. Shared IDs remain ambiguous; names are not merged.
- PDF text extraction is **review-only**, with no dates published automatically.
  Poppler runs in a separate process with a 12-second timeout, 10-second CPU,
  256 MiB address-space, 2 MiB output and 40-page limit. Scans retain at most
  20 short 2027 evidence excerpts; encrypted, scanned or malformed files remain
  review items. No OCR, paid API or new Python dependency is used.
- UCI detail responses already fetched in the run are reused for calendar
  verification. Failures are not immediately retried in the calendar phase.
  A 304 can reuse previously fully validated detail evidence only when the
  current calendar identity/country/dates still agree; changed calendars wait
  for fresh detail evidence or review.
- Retry-After persists even on the last retry/non-retryable response. Reports add
  recognized2027Sources, sourcesWith2027Evidence, newlyConfirmedRaceDates,
  new2027RacesDiscovered and importantUnresolvedSources. Evidence mentions are
  explicitly distinct from validated date observations.

Limitations: PDFs cannot auto-publish; Belgian JSON APIs and JavaScript-only
Dutch calendars still need validated real response fixtures and dedicated
readers. No discovery-yield increase is claimed until a full live report exists.
The daily 04:17 UTC schedule and independent race-source-data publication remain.

## Reader version 5: event dates instead of navigation-year matches

A targeted inspection of live FFC/FCI pages on 12 November 2026 identified two
reader defects: FFC's shared Haute-Savoie UCI 2027 navigation was counted as race
evidence, and FCI's PISTA/FUORISTRADA navigation could invalidate a road race.
Evidence now requires an explicit full 2027 date; federation category checks use
race-specific fields and published FFC junior codes (MJ/WJ, 1.14/2.14 and
1.21/2.21, including the displayed .0 variant), excluding unrelated navigation.

The scanner now queries the official FFC road calendar in 27 supported 14-day
windows covering 2027. The form supports only 1–14 days: a 365-day request is
silently reduced to one day. Scoped event cards supply exact names, road
discipline, explicit dates and official detail links. A matching known French
race is followed and independently verified by the existing detail reader.
Calendar/detail date disagreements block publication. No event URL is guessed.
The existing discovery budget, transport protections and one-hop bound remain.
Discovery leads survive 304 responses and budget exhaustion.

FFC's explicit French multi-day ranges now publish both dates when season and
stated duration agree. Supported federation detail URLs in secondary sources
can also supply verified dates. First confirmations enter confirmed2027;
subsequent verified changes use the existing overrides feed. The website already
consumes this feed without an application deployment; no UI changes are needed.
2026 records, existing verified dates and conflict protections remain intact.

Live source examples used for validation:
- https://competitions.ffc.fr/calendrier/?discipline=1&debut=01%2F03%2F2027&nbjours=14
- https://competitions.ffc.fr/calendrier/?discipline=1&debut=01%2F06%2F2027&nbjours=14
- https://competitions.ffc.fr/calendrier/competition/2026/4221073005/la-cote-dor-classic-u19/
- https://www.federciclismo.it/ricerca-gare/dettaglio-gara/?raceid=179377&site=strada_it&mese=03
- FFC codification: https://ffc.fr/app/uploads/sites/2/2024/04/Codification-epreuves-route-bareme-points.pdf

Regression dates in test_federation_dates.py are explicitly synthetic; they are
never published. A separate targeted replay of downloaded live pages exercises
the same confirmation/overlay pipeline, without publishing fixture output.
Unsupported prose/PDF calendars and newly named non-UCI races still need further
readers or identity review; a page-wide year alone is not sufficient evidence.

## V6: FFC races absent from the archive

V5's completed run 43219083704 (12 November 2026) inventoried 14,029 sources,
accessed 10,168 successfully, failed 65 and deferred 3,796. It published 24 new
2027 editions of known races. Its calendar evidence contained 242 road detail
URLs, only 111 of which were inventoried. New names were the measured gap.

V6 follows all explicitly dated FFC road calendar entries within the existing
200-link discovery budget, including unknown names. Publication requires exact
calendar/detail name and event ID agreement, a single Route header, an explicit
metropolitan French department, a supported U19 men/women event code, season
2027, explicit dates and matching duration. It reuses the FFC date reader.
Unknown categories, overseas/unknown locations and ambiguous records require
review. A URL's year does not prove the event's season. No coordinates are guessed.

New races use the existing confirmed2027 hashed IDs and complete website schema;
source2026Id is empty when no unique archive match exists. Calendar and detail
links are retained in sourceLinks and scanner state. Exact name/country/category
deduplication and stable-ID conflict checks prevent duplicate publication.
Calendar/detail evidence survives 304s; only sources successfully checked in the
current run authorize a new publication. Conflicts are reported even when neither
detail proposes a change to the currently published date.

Reports add official2027CalendarEntriesDiscovered (unique FFC detail URLs),
calendarEntriesMatchedToKnownRace (verified identities),
federationDetailPagesVerified, duplicatesSkipped and existingDatesUpdated.
Existing UCI calendar counters remain separate. A parsed calendar is discovery
information, not a confirmed date. Known non-U19/ambiguous calendar entries are
retained as review candidates until a reader can establish eligibility.

Real event markup in data/fixtures/ffc was captured on 12 November 2026 from:
- https://competitions.ffc.fr/calendrier/?discipline=1&debut=01%2F03%2F2027&nbjours=14
- https://competitions.ffc.fr/calendrier/competition/2027/4436272001/classic-coeur-de-brenne-u19/
- https://competitions.ffc.fr/calendrier/competition/2027/4877114003/boucles-de-seine-et-marne-souvenir-bernard-maillet/

The fixtures retain event markup, omitting navigation and contact forms. A
three-response replay proves publication with neither race in the archive,
repeat/304 persistence, conflicts and stable-ID rename rejection. This replay
is test output, never production feed publication. The real KNWU sample
https://mijn.knwu.nl/calendar/races/100578 returned 403; no restriction was
bypassed and no speculative KNWU parser was added. Italy/Belgium and ambiguous
legacy IDs remain follow-up work. PDF evidence remains manual-review-only.

The V6 upgrade invalidates only FFC validators; unchanged V5 readers retain
their conditional-request caches. Subsequent checks of a newly discovered FFC
race revalidate its strict category and stable ID even without a discovery alias.

## V7: actionable review reports and conservative non-junior classification

The completed scheduled V6 run 43370159673 (13 November 2026) had 7,213 review
items. Of its 204 `identity_conflict` items, 203 were ordinary eligibility checks:
the substring `ambiguous` also matched `unambiguous`. V7 uses word boundaries
and explicit review categories. Missing detail pages, unverified eligibility,
identity conflicts and date conflicts are distinct. Real date/identity conflicts
remain first in the important-unresolved list. Identical repeated evidence from
race aliases is displayed once, while distinct source URLs/date pairs remain.
`uniqueSourcesRequiringReview` counts distinct non-deferred URLs, separately
from the existing review-item counters.

FFC Men Elite UCI codes are classified for reporting only, using the same strict
single-event header, official ID, 2027 season, metropolitan location and existing
date/duration reader. Exact calendar/detail identity must agree before counting
an entry in `ffcNonJuniorEntries`. Unknown codes, mixed/junior labels, missing
identity and failed fetches remain for review (`ffcEntriesAwaitingVerification`).
Previously verified evidence or an associated 2027 race cannot be silently hidden
by an exclusion. Classification evidence remains in state.json as `ffcNonJunior`;
all sources are still revisited daily, including excluded events. It survives
304 responses but cannot hide a current timeout or access restriction.

Public detail markup inspected on 13 November 2026:
- https://competitions.ffc.fr/calendrier/competition/2027/4107012001/faun-drome-classic/ (`ME.1.PRO`)
- https://competitions.ffc.fr/calendrier/competition/2027/4107012002/faun-ardeche-classic/ (`ME.1.PRO`)
- https://competitions.ffc.fr/calendrier/competition/2027/4892426001/paris-nice/ (`HIS.2.0`, deliberately remains unsupported)

Fixtures retain event markup from these actual pages. A targeted replay of all
three full downloaded pages tests classification, unknown codes, deduplicated
requests, 304s and fetch failures. Reclassifying the previous report gives 203
eligibility checks and one actual date conflict, without modifying its feed.

Exact normalized identity and official-ID indexes replace repeatedly scanning
the entire race collection for each FFC candidate. Non-FFC V5/V6 conditional
caches remain compatible; only the changed FFC reader needs a fresh baseline.
Publication rules, existing feeds, all 2026 records, daily schedule, transport
limits, Retry-After and separate data publication remain unchanged. No new
external service or dependency is required. KNWU/Italy/Belgium readers, legacy
ID ambiguity and automatic PDF publication remain separate follow-up work.


## Public scan history

`/scans` groups published run summaries by Europe/Ljubljana date, including
zero-change runs and multiple runs on one day. `public/data/scan-history.json`
backfills 30 existing reports from data-branch commits (28 October–13 November
2026); each full-report link is pinned to its original commit. It also provides
a fallback if the live archive cannot be read. No report is invented for a
missing day or an in-progress/failed workflow.

The publisher restores and appends `scans.json`, keyed by `lastRunAt`, and writes
each future full report to `scans/<numeric timestamp>.json`. It builds on the
previous tree so old report files survive subsequent publications. Restore also
indexes the previous snapshot with an immutable commit link, preserving scans
produced by older workflow versions during rollout. Existing complete/live and
concurrent-head checks still apply. The homepage links to history below the
race area and in the footer instead of loading the technical status panel.
# V8: scheduled fallbacks and clearer source coverage

- The primary schedule remains 04:17 UTC (05:17 CET / 06:17 CEST). Two fallback
  triggers at 06:47 and 08:47 UTC reduce dependence on a single GitHub scheduled
  event. GitHub can delay any scheduled event; these are not guaranteed start times.
- After restoring the last published snapshot, scheduled runs skip expensive work
  if a complete live report already finished on the same Europe/Ljubljana date.
  Push and manual runs always execute. The existing concurrency group serializes
  publishers. Failed, incomplete, missing, malformed and future-dated reports do
  not suppress a scan. A skipped run never republishes the restored report.
- Three consecutively failed resources on one host, each exhausting its existing
  bounded network/server-error retries, defer that host for the rest of the run.
  Successful responses (including 304) reset the streak. Individual 404s do not
  trip this breaker. Other hosts continue; the next run tries the host again.
- `sourceOutcomes` and `countryCoverage` in the report distinguish structured
  evidence, calendar discovery, explicit non-junior exclusions, pages requiring a
  reader/review, historical pages, pages with no detected target-year evidence,
  errors and deferred sources. These are disjoint source outcomes, not counts of
  newly published races. Shared sources count once per associated country, so
  country totals can overlap. Stale attempts from prior runs are excluded.
- A bare 2026 copyright/footer no longer makes a homepage a historical calendar.
  Historical classification requires a 2026 URL or date-shaped 2026 evidence and
  no target-year evidence. No detected 2027 evidence does **not** prove that no
  2027 races have been published. V8 re-reads older snapshots once to reclassify.
- All existing category, identity, date-conflict and publication safeguards remain
  in place. This version does not claim a new Swedish event parser.


### Reader V9: explicit junior eligibility (2026-11-16)

V9 adds FFC Coupe de France U19 codes 3.74/3.74.0 (one-day) and
3.75/3.75.0 (stages), and junior UCI class 2 and space-separated codes.
The shared code reader is used both for new events and linked editions.
Mapping source: [FFC calendar codification, 26 October 2026](https://ffc.fr/app/uploads/sites/2/2026/06/Titre-I-Annexe-II-Organisations-au-calendrier-FFC-20261026.pdf).
Stage/result suffixes E/G remain unsupported to avoid publishing a stage as a race.
An explicit Contre la Montre event title yields Time trial, not Road race.

FFC metadata now joins nested spans inside official label/value rows. Inline
label:value fields (including FCI categories) and label colon variants are read;
duplicate fields are rejected. A new FFC event with an unmapped 1.x/2.x code can
be confirmed only when its structured event category exclusively states U19 or
Junior plus one gender. Menus, titles alone, mixed age fields, missing gender,
contradictory known elite codes and conflicting explicit categories cannot
supply this evidence. Existing identity, road header, season, metropolitan
location, exact date/duration and calendar/detail conflict checks still apply.

Live verification against four previously unresolved FFC details confirmed:
Pévèle Carembault Classic (4 April 2027), La Classique des Pyrénées (8 May),
Contre La Montre Champenois (16 May), and Ronde de Saône et Loire U19 (23 July
start). This is reader verification, not a claim that all four are new to the
published catalogue; the normal pipeline still deduplicates them.
The captured Pévèle event header is a regression fixture. V9 increments the
reader version so cached V8 observations are not reused without rereading.

### French open races (24 December 2026)

French riders of 17 and 18 hold a licence by sporting level (Open 1, 2, 3 or
Access) and start in the races of that level together with adults
(FFC rules, Titre II Route 2026, "Coureurs U19" and art. 2.1.2).
The FFC calendar therefore lists most races juniors ride under an Open class,
not under a U19 class, and the reader used to set all of them aside as
non-junior.

`ffc_discovery.OPEN_LICENCE` names the classes that are now published, for
one-day (1.) and stage races (2.): 12.5, 12.6, 12.7, 24, 24.0, 24.1, 24.2, 25,
25.0 and 25.1. In the 2026 results juniors rode in 98-100 % of the races of
these classes.

| Left out | Why |
| --- | --- |
| Elite and Open 1 only (1.12.1, 1.12.4) | Juniors rode in 44 % of the 2026 races |
| Access only (1.27, 1.27.2 to 1.27.4) | Local beginners' races, about 900 a year; an editorial decision, not a missing reader. Published as a women's race when the title names U19 women (30 December, below) |
| A name that states only other ages (U15, U17, Masters) | Not a race for juniors |

- The record carries `openRace: 1` and a status that says the juniors start with adults.
- The sex comes from the name: "H/F", "+ Femmes" or ", Dames" is a race for both,
  only "Femmes" or "Dames" a women's race, anything else a men's race.
  A name with "CLM" is a time trial.
- French organisers reuse one name for several races. Open races are published
  after the junior ones, earliest first, one per name; the others are counted in
  `ffcOpenSharedNames`. They never open a review item.
- `follow_open_race` keeps the record when the FFC renames a race with the same event number.
- Event pages of published open races are read weekly, as long as the daily FFC
  calendar agrees with the published dates (`ffcOpenRecheckedWeekly`); a changed
  date is read the same day.
- `ffcOpenRaces` counts the new races of a run.
- On the website a French open race is never merged with another race unless the
  FFC event number is the same (`isFfcOpenRace` in `source-updates.ts`), and it
  never hides a junior women's race of the UCI calendar.

## V10: weekly rotation, parked hosts and actionable review (26 November 2026)

Measured on the 25 November run: 14,281 sources, 2 h 37 min, 121 sources with
readable 2027 evidence, 3,813 deferred URLs (3,226 from one host that denies
access every day) and 7,529 review items. 3,168 of the review items came from a
legacy `hadTargetEvidence` flag set by pre-2027 readers that never reset, and
2,646 more only from carrying the previous run's flag forward.

**Weekly rotation.** A source is *cold* when its last full read (current reader
version) was successful and found nothing that can affect 2027 data: no
observations, no supported records, no 2027 dates, no validated 2027 history,
no FFC calendar/detail/non-junior record, no UCI detail, no review reason and
no discovery links. Cold sources are checked on a deterministic weekly slot
(`sha256(url) % 7`), with a catch-up if more than 7 days passed. Sources with a
2027 URL, sources linked to a 2027 race, discovered sources and federation
calendar seeds are always checked daily. A cold source linked from a page
checked today is promoted and checked the same day. New sources, errors and
deferrals are never cold. A reader version change makes every source hot once.

**Parked hosts.** `state.json.hostBlocks` counts consecutive calendar days on
which a host was blocked (repeated 403, 429/Retry-After or repeated network
failures). After 3 days the host is parked: its sources are not requested and
the report contains one `host_parked` review item instead of thousands of
deferrals. One source per parked host (the least recently tried) is probed
weekly. Any reachable response (success, 304, or a page-level 404/410)
releases the host and its sources return the next day.

**Review reasons.** Each full read computes `reviewReasons`; nothing stays
flagged because it was flagged before. A changed page without 2027 evidence is
not a review item. Reasons, most important first: `lost_2027_evidence`
(validated 2027 observations are no longer readable; persists until resolved),
`unsupported_or_changed` (a supported reader raised a parse error),
`needs_reader_2027` (2027 dates but no reader), `redirected`. PDFs are review
items only when they mention 2027 (`pdf_2027_review`). On a 304 the previous
reasons are reused; pre-V10 records are reclassified from stored evidence.
`had2027Evidence` replaces the legacy `hadTargetEvidence`.

**Reporting.** `status.json` adds `scheduledSources`, `notDueToday`,
`promotedFromRotation`, `parkedHostSources`, `parkedHosts`, `reviewByHost`
(review items grouped per host) and `hostsWithoutReader` (sources reached
without a usable reader, ranked by linked races: the priority list for new
readers). `sourceOutcomes` adds `notDueToday` and `parkedHost`. A report is
`complete` when `attempted + notDueToday + parkedHostSources == totalSources`;
skipped sources keep their previous records and are never counted as successful.

**Full scan.** `run.py --full` ignores the rotation and parked hosts. The
workflow does not expose this yet; adding a `full` input to
`.github/workflows/daily-sources.yml` needs a push with the `workflow` scope.

Simulated on the 25 November state: about 1,900 URLs per day once the
denying hosts are parked (about 35 minutes of serial FFC requests instead of
about 2.5 hours), and 320 review flags on readable sources instead of 7,189,
before redirects, conflicts and eligibility items are added. The rules that
decide what is published are unchanged; READER_VERSION stays 9 because no
reader changed.

## V11: one item per FFC event and redirects read at their new location (27 November 2026)

Measured on the 27 November run: 866 review items, 706 of them on
`competitions.ffc.fr`. 347 FFC event pages were reported twice (once as
`needs_reader_2027`, once as `eligibility_unverified`), 7 were empty two-week
calendar windows and 60 sources were `redirected`.

**One item per FFC event.** When an FFC calendar entry awaits U19
verification, the page's own `needs_reader_2027` item is merged into the
`eligibility_unverified` item (other reasons are kept in `reasons`).

**Explicit non-U19 FFC codes.** `ffc_categories.NON_JUNIOR_CODES` lists the
Annexe II road codes whose official label names only non-U19 categories
(Elite/Open/Access, U23, Masters, women without U19, U17 and younger,
cyclosportives/randonnées, professional criteriums, other-category
championships, Coupe de France N1/N2/N3). Women Elite UCI classes (`WE.x`)
are excluded like `ME.x`. Every U19/junior code and every label that does not
name a category (club, gentleman, corporatif, circuit fermé, divers, Avenir,
Outre-Mer, contre-la-montre pour toutes et tous, brevet jeune cycliste) stays
in review. This is a reporting exclusion only; the same safety checks apply
(clean header, 2027, U19/junior not mentioned, known editions stay in review).
On a random sample of 40 current `eligibility_unverified` pages, 39 are
excluded; the remaining one is `1.52` (unlabelled).

**Empty FFC calendar windows.** A search window that shows both
"0 compétition du … au …" and "Aucune compétition à la date sélectionnée" is
a complete read (`ffcCalendarEmpty`), not a missing reader. A layout change
falls back to review.

**Redirects.** `transport.moved_resource` accepts a redirect when the
resource is the same: the identical path and query on a new host (rfec.com to
the regional federation on the same platform, swisscycling.ch to
swiss-cycling.ch, www/non-www), or a new path of the same depth on the same
site (hri.is `/vidburdur/585` to `/keppni/671`). The page is then read at its
new location with the normal readers (host dispatch uses the new URL) and
`state.json` stores `movedTo`. Redirects to a home page, a shallower or
deeper page, a login/error page or a different resource stay `redirected`.
`status.json` adds `movedSources` and `report.json` adds `movedSourcesList`
(old and new URL) for updating stored links in bulk; the race data on `main`
is not rewritten by the scan. On the 27 November state, 67 of 85 redirected
sources are accepted.

Publication rules are unchanged; READER_VERSION stays 9 (FFC event pages,
calendar seeds and redirected sources are rechecked daily anyway).

## Place names, championships and sidebar dates (30 November 2026)

Measured on the 30 November run: 0 new dates, 2 UCI calendar entries in
`needs_manual_review`, and 10 `needs_reader_2027` items on `www.pzkol.pl`.

**UCI venue is not a place name.** The UCI "venue" field is organiser free
text: street addresses (`Stasegemsesteenweg 93`), club seats (`Siège Social`),
people (`GILLET Jean-Louis`) or `TBC`. `core.clean_venue` keeps a venue only
when it reads as a place name. `read_uci` no longer replaces a reviewed place
(a place change also discards the map position); it only fills an empty one.
New UCI editions use the cleaned venue or the linked 2026 place.

**Championships per junior category.** World (`CM`) and continental (`CC`)
championships span every category, so their competition dates are not the
junior race days. They are entered by hand in `src/lib/uci-2027.ts` as one
record per category (`uci-2027-81391-mj`, `uci-2027-81391-wj`). The UCI
calendar loop counts them as `calendarChampionshipsKnown` instead of manual
review, and `read_uci` never rewrites their dates with the envelope.

**Sidebar dates are not race evidence.** pzkol.pl race pages list other
upcoming events (`div.callendar-item`), e.g. January 2027 cyclo-cross races.
`Page.sidebar_lines` marks that text and `has_year_dates` ignores it; the race's
own `Data:` row is still read. Pages return to the weekly rotation after their
next full read. The reader version is unchanged so this does not force a full
re-read of every source.

## Portugal, Ireland, Germany and the Balkans (21 December 2026)

New national calendar readers, all in `national_calendars.py`, with the
honest User-Agent and only sources whose robots.txt allows reading.

| Reader | Country | Source | What counts |
| --- | --- | --- | --- |
| `FPC` | PT | the season form of fpciclismo.pt/calendario (one POST) | classes 1.14/2.14 and names with Sub19 are junior races; 1.13 and the women's cup (1.19) only continue confirmed races |
| `Cycling Ireland` (IE) and `Cycling Ireland (Ulster)` (GB) | IE, GB | the event feed behind cyclingireland.ie/events/find-an-event | no categories: only races confirmed as U19 in 2026; the county decides the country |
| `Baden-Württemberg` | DE | PDF on wrsv.de, transcribed in `data/bawue-calendar-2027.json` | confirmed races, plus rows that name the juniors |
| `NRW`, `SRB`, `RSV MV`, `RSV NDS` | DE | regional federations of Nordrhein-Westfalen, Sachsen, Mecklenburg-Vorpommern and Niedersachsen (since 27 December, see below) | no categories: only confirmed races |
| `FRC`, `BCU` | RO, BG | The Events Calendar API of the federation site | road series without categories: only confirmed races |
| `KZS`, `HBS` | SI, HR | month pages of prijavim.se and the leagues on each event page (weekly cache) | "OCK - mladinci" is a junior race |
| `CFM` | MK | cfm.org.mk/api/races | the federation's junior categories |

**Name keys.** `race_key` has a rule per country (`NAME_KEYS`) where the
calendar writes one race differently each year: numbered Portuguese cup
rounds, Irish GP/Grand Prix and stage suffixes, Romanian series labels,
Slovenian dates and league labels. `core.normalized` transliterates Cyrillic;
before, every Cyrillic name became an empty string and all Macedonian or
Bulgarian races shared one identity.

**Places.** Where the calendar gives this season's place (`currentPlace`), a
race that moved gets the new place without last year's map position. "a
definir" leaves the place empty; `fill_places` adds it once it is published.

**Championship days.** A national championship listed only as a whole event
(26-27 June) keeps those dates and says that the junior race day is not
published yet.

**Report.** Calendars without age categories only count the other events
(`withoutCategory`); most of them are adult races, not missing junior races.

**The PDF transcription** is used only while the page links that exact PDF. A
new version appears in the report as `pdf_2027_review`.

**German regional federations (27 December 2026).** rad-net.de, the national
calendar, disallows automated reading, so each region needs its own source
(`german_regions.py`; Niedersachsen is `LowerSaxony` in `national_calendars.py`):

| Reader | Source | A date that does not count yet |
| --- | --- | --- |
| `NRW` | "Terminkalender Straße", the PDF linked on radsportverband-nrw.de; read by its column headings | "Termin bisher nur angelegt" |
| `SRB` | the table on s-r-b.de/wettkaempfe-und-events | every status except "Ausgeschrieben" |
| `RSV MV` | the events list on radsport-mv.de, with the national championships | "vorläufig", "voraussichtlich" and similar notes |
| `RSV NDS` | The Events Calendar API of radsportverband-niedersachsen.de | "vorbehaltlich Zustimmung …" in the description |

None of them gives age categories, so a row only continues a race confirmed as
U19 last season. A row of ten days or more is a series of evening races without
its race days and is skipped. `german_key` joins the names that change more than
the edition number. These calendars may move a race more than six weeks, but only
when they name the same town (`moves_in_town`). The note on the website says that
the date comes from the regional federation (`published_in`; a new wording needs
its translations in `src/lib/dict/race-data.ts`).

Checked on the same day and not read: Bayern (a Google calendar, disallowed in
robots.txt), Berlin (denies access), Schleswig-Holstein (touring rides only),
Thüringen, Brandenburg, Hamburg and Saarland (no 2027 road dates yet). No working
calendar was found for Hessen, Rheinland-Pfalz, Sachsen-Anhalt and Bremen.

**Not readable or not final on 21 December 2026.** British Cycling and
Cycling Time Trials deny automated access and rad-net.de disallows it in
robots.txt, so Great Britain outside Northern Ireland and the rest of Germany
had no reader. Serbia has published a proposal and Greece a draft; both wait
for the final calendar. No 2027 road calendar was found for Bosnia and
Herzegovina, Montenegro, Albania and Kosovo; Bulgaria and North Macedonia are
read already but have not entered 2027 road races. (Greece is read since 23 December and Great Britain
since 24 December, see below.)

## Season change (21 December 2026)

The reader and the website move to the next season by themselves, without a
change to the code. What still needs a person is listed below.

| From | What changes |
| --- | --- |
| 1 November | the reader looks for the next season (`season.py`); the website offers it in the season list and labels the finished one as an archive |
| 1 December | the calendar opens with the new season (`src/lib/season.ts`), unless no race of it is published yet |

**Data.** Every season has its own table in `overrides.json`: `confirmed2027`,
`confirmed2028`, … with IDs `uci-2028-*` and `confirmed-2028-*`. Tables of
finished seasons are no longer changed and stay on the website. A race of the
finished season is the previous edition of its next one; `source2026Id` holds
the ID of that previous edition in every season. A race may skip a season.

**State.** On the first run of a season the evidence of the old one is dropped
and every source is read again. Hosts that refuse access and pages that no
longer exist stay known.

**Stored names** from the first season (`had2027Evidence`,
`needs_reader_2027`, `pdf_2027_review`, `calendarVerified2027`, …) are kept.
They mean "the season being read"; `targetYear` in `status.json` names it.

**Federations that have not published yet.** An empty calendar, a redirect to
the previous season or a list with dates of an earlier season (FCI) counts as
"not yet published". The Belgian calendar follows the Google sheet its own
page names.

**Still by hand.** Calendars published only as a PDF have to be transcribed
each season: `data/bawue-calendar-<year>.json`, and
`data/belgian-calendar-<year>.json` if the Belgian feed is late. The report
lists such a PDF as `pdf_2027_review`. A federation that redesigns its site
needs a new reader, as in any season.

**Tests.** The fixtures are pages of 2027, so every `test_*.py` first imports
`pinned_season`. `season_2028.py` runs the reader one season later in its own
process. To read another season by hand, set `YP_SEASON=2028`.

## Greece, Cyprus, Lithuania, Luxembourg; moved and cancelled races (23 December 2026)

**New calendars** (`federation_tables.py`). These calendars have no event numbers: a row's
ID is a hash of its name and categories, so it survives a new date.

| Reader | Country | Source | What counts |
| --- | --- | --- | --- |
| `EOP` | GR | the season's PDF on hellenic-cycling.gr, found on its calendar page | rows with K19; the later, longer version marks each category with an X |
| `CCF` | CY | the season's PDF on cypruscycling.org | Road Cup rounds and national championships, in which the federation's rules rank juniors; not U23 or U15 ones |
| `LDSF` | LT | table on ldsf.ldsf.lt/calendar | "Jauniai" is a junior race, "Visos" (all) an open race; a date "to be specified" waits |
| `FSCL` | LU | the federation's published Google sheet, tab "Route <year>" | JUNIORS; the 2027 tab is not online yet |

`pdf_table.py` reads those PDFs automatically: `pdftotext -raw -bbox` gives every
word with its position, and the position tells the column. It works under the same limits as
`pdf_evidence.py`. When a new layout gives no rows, the report says so
(`pdf_2027_review`) and nothing is published. The 2026 Greek calendar read this
way gives 145 of its 147 junior races exactly as they are in the archive; the other
two are the national championship, which the archive splits by day.

**Moved races.** A published race follows its own event number to any date in the season
when the name agrees; before, only within a week. A known race that the calendar
moves more than six weeks gets its new edition when the name is a full one, stands
on one date and has one clear earlier edition.

**One name, several races.** Entries that share a name on separate dates in different
towns are one race per town ("… – PEGO"). Weekly races in one town stay in the
report. A race that is still listed under its own number is never matched to another entry.

**Names with cadets and juniors.** "CADETE Y JUNIOR FEMENINA" and "nieuwelingen en junioren —
Junioren" no longer count as races of the younger group.

**Cancelled races** (`calendar_changes.py`). When a national calendar cancels an entry with
the number of a published race, the race gets `state: cancelled`: the website shows
it as cancelled and alerts those who saved it. When the calendar lists it again, the
mark is removed; an organiser's own cancellation is not. If another calendar still
lists the race, or it is a UCI race, a person decides. More than ten at once change nothing.
A coming race that its calendar, read without errors, no longer lists at all appears as
`maybe_cancelled`; nothing changes on the website.

**FFC events of another class** (elite, masters: 753 of the 1120 pages read on
23 December) are read weekly instead of daily. The FFC calendar still lists all
of them every day: a different number, name or date there means that the page is read the same day.
Races on the website and unclear events stay daily.

**Less noise in the report.** FCI pages of other disciplines and a PDF whose rows are already
transcribed are no longer review items. A calendar that had at least five entries and
turns empty is reported until it can be read again.

**Not readable or not final on 23 December 2026.** Slovakia and Latvia answer 403 and the
Swedish entry pages name no junior class. Serbia
has a proposal, Iceland a first draft and Moldova two versions that disagree on the
national championship. Czechia, Finland, Bosnia and Herzegovina, Montenegro and Bulgaria
have not published 2027 road races.

## Denmark, Great Britain and Hungary (24 December 2026)

**New calendars** (`event_lists.py`).

| Reader | Country | Source | What counts |
| --- | --- | --- | --- |
| `DCU` | DK | sportstiming.dk/events, where the Danish federation publishes its races, and each race page | licence classes: U19 and U19P (girls) of their own are junior races, "Elite (A,B,U19)" is an open race |
| `The British Continental` | GB | the magazine's subscribable calendar (`road.ics`) | "National Junior Only" races, the national junior championships and women's races that are a round of the Junior Women series; other races only continue one confirmed as U19 |
| `MKSZ` | HU | bringasport.hu/versenynaptar and each event page | road events whose announcement gives U19 or WU19 a start; without classes only confirmed races |
| `Tour de Mátra (organiser)` | HU | the title of tourdematra.hu | one known race |

**Denmark was wrongly given up.** On 20 December the federation's calendar page was judged closed to
programs because of a comment in its code, without trying it under the reader's own name. Under that
name it answers in full. A source is judged only by its answer to the name the reader really uses.

**Denmark.** The event list gives the first day and the position of each event; the race page gives the
classes, the country and the last day. Race pages are read weekly, at most 60 a day, so the
first full reading takes two days. Events in Sweden are left out: their pages name no
junior class. Mass rides group riders by age ("U19 Drenge/Piger") without licence
classes and are not races here. Stages that had a page each in 2026 are one race in 2027.

**Great Britain.** British Cycling denies automated access and is not read. The British Continental
republishes its series calendar in a feed made for calendar programs. The note on the
website names the magazine instead of a federation calendar (`published_in`). Its
robots.txt asks for five seconds between requests; `transport.HOST_PAUSE` keeps to it. British Cycling's
list of 22 December 2026 has the same dates for all ten rounds and both championships.

**Hungary.** The federation enters most road races between February and April; on 24 December the calendar
held only cyclo-cross. The reader was checked on the archived calendars of March and June 2026: 36 of the
43 road events in them carry the name of a race in the 2026 archive.

**Not readable or not final on 24 December 2026.** Scottish Cycling has a provisional PDF without
junior categories, Welsh Cycling no road calendar yet, and Cycling Time Trials denies access. The dates of Brigetio KSE
(HU) are marked "planned" on the club's site and wait until they are confirmed.

## Sweden and Wallonia (24 December 2026)

**New calendars** (`federation_lists.py`).

| Reader | Country | Source | What counts |
| --- | --- | --- | --- |
| `SWE Cup` | SE | the federation's page of the season, `scf.se/landsvag/swe-cup-landsvag-<year>/` | every round, as an open race for men and women |
| `FCWB` | BE | the calendar of the Walloon federation (`fcwb.be`), one search for all coming road races | "U19", "MJ", "WJ", "Dames juniores"; class 1.16 without the word junior or jeunesse only continues a race confirmed as U19 |

**Sweden.** The page gives only dates and towns. By the rules of the 2026 cup Junior Men ride "Herrar B"
with U23, elite and masters, and Junior Women "Damer A" with older women, so no round is a junior-only race.
`SWECup.ROUNDS` connects a town with the round's own name in 2026 ("Falun" is ByggPartnerloppet). When a season's
page does not exist yet (404) the season counts as not published; any other error is reported.
The national championships of 2027 have a place but no exact dates and are not listed.

**Wallonia.** On 24 December the calendar held no road race for 2027, only cyclo-cross and mountain bike, so the
reader waits for them. It was checked on the stored months of May and July 2026: it finds every race
of the archive with a U19 class. "Annulé" before the town or name is a cancelled race; "Reporté" waits for a new date.

**One race in two Belgian calendars.** The national calendar calls a race by its town ("Jemeppe"), the Walloon one
by its title ("GP BECCO", Jemeppe-sur-Meuse). With `same_day_same_race` a reader takes a published race of the same
sex and day for its own when the town or two distinctive name words agree (`same_race_and_day`), unless its
calendar lists that race under another number.

## Where the races are (26 December 2026)

Half of the published races had no position, so the map showed them all on one amber dot in the middle of their
country. The last step of a run (`locate` in `locations.py`) now fills `lat`, `lon` and `precision`; `locationsFilled`
in `status.json` counts the races it changed.

**France.** Every FFC event page has a small map with the town of the race, by the FFC's own note "pas l'endroit
précis mais la ville de la compétition". Its point is used as it is. The place of these races was only the department;
when a commune within 12 km of the point is in the name of the race ("GRAND PRIX DE LA VILLE DE ROANNE"), it becomes
the place and the department the region. The nearest commune alone is not used: in 50 of 119 cases it was a neighbour.
A position from the last edition stays until the FFC's point is more than 15 km away. An open race stored without a
position is read again the same day instead of waiting for its weekly turn.

Some event pages show the organiser's office instead. The first run put the two races "Classic Région Sud U19 - Hautes
Alpes" at the committee in Marseille, 98 km from that department. So when the name of a race contains a department
(`data/departments.tsv`, only names of several words: "Landes" or "Nord" mean other things too) and the point is more than
25 km outside it, the name counts: the commune of that department in the name, or else the middle of the department as an
approximate position. The other 187 French positions of that run were inside their department.

**Other countries.** The calendars name a town, and `data/places.tsv.gz` knows where it is. The list has the places of
GeoNames (CC BY 4.0): towns above 500 inhabitants everywhere, communes or villages where a calendar names them, and
places of the 2026 archive that GeoNames does not settle. `build_places.py` makes it by hand from the GeoNames
downloads; the daily run only reads it. The rules are strict, because a wrong pin is worse than none:

- the region of the calendar decides ("Viella" in Asturias is not Viella in Lleida);
- without a region a name counts when it has one meaning, or one that is ten times larger than the others;
- a name of several towns gives the first one, but none when they are more than 100 km apart.

Checked on 1,990 places of the 2026 archive outside France: 1,419 found, 1,399 of them within 15 km of the known
position. Among the other 20 are errors of the archive, such as La Palma (Murcia) placed in Huelva.

**No news for visitors.** `history.json` drives the push notifications and the digest, so these changes are only
counted and not listed there.

## Austria's calendar moved (26 December 2026)

`cyclingaustria.at/kalender` answered 503 in the night of 26 December and 404 in the afternoon; the site now links to
`/index.php/kalender`. The reader uses that address, which a Joomla site answers with and without rewritten URLs. It gives
the same 162 events as before. Both approved road races have no junior category, so Austria has no published race yet.

## French races for U19 women, Estonian classes and last year's edition (30 December 2026)

**French titles that name U19 women.** Women of 17 and older may start in the men's U17 and Access races (FFC rules,
Titre II Route, art. 2.1.12). The class of such a race is 1.31 (U17) or 1.27 (Access), and only the title says that the
women race too: "VINEUIL - U17H + F U19 et +". `ffc_discovery.WOMEN_U19` knows the spellings ("F U19 et +",
"Femmes U 19", "FU19+", "féminines J-S", "Femmes 17 ans et +", "U19 F"). Such a race is an open race for women, and its
status says who else starts. The men of the race are not published: U17 riders are too young, and Access-only races of men
stay out as before. "U17 + F" or "Access H/F" without the age is not enough. The women's class 1.34 accepts the same
spellings, and `is_settled` reads a page again the same day when a rule like this one changes its answer.

The event page now settles a race that last year's results had left `conditional`; before, it stayed a review item
("U19 eligibility needs confirmation") although this season's page states the field.

**Estonia.** The list on ejl.ee has the first day and no classes. The reader now opens the event page (`EJL.parse_detail`,
weekly cache) for the last day, the place and the classes MJ, NJ or M/NJ. When the page names none, it reads the race guide
linked there ("juhend", a PDF on portaal.ejl.ee), but only a guide that mentions this season. Most guides appear a few weeks
before the race; until then an event only continues a race confirmed as U19. A class list at the end of the name
("(M/NU, M/NE)") is complete, so nothing else is read. "võistlus jääb ära" in the name is a cancelled race. `estonian_key` recognises
the championships and tours whose sponsor changes. Checked on the 15 events of 2026 the archive has as
confirmed: for 9 the reader finds exactly the archived categories; the pages of five time trials name no class, and the guide
of the cancelled Otepää Rattaralli was not checked.

**Last year's edition** (`edition_links.py`). Editions are matched by name, but French organisers reword the title every
year. The FFC keeps the event number, so a published race without `source2026Id` gets the earlier race with the same number
when the categories overlap, the dates are within 60 days of the anniversary and a word that names the race is in both titles
("VANDEINS", not "Open" or "Prix"). 51 of 58 such pairs are linked; the others moved to another town or have a record that
already continues them. `linkedToEarlierEdition` in `status.json` counts them. Riders who saved last year's race hear about the new date.
