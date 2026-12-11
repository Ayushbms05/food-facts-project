# IngrediScope — Phase 2 Development Report

Version: 0.12 (P2.3a verified; P2.3b candidate)

## P2.0 — Baseline audit

The team-provided terminal output confirmed clean, synchronized `main` at
`09d05d80b8ca4adaa010072ce85ed6e54cb2f995` and creation of
`feature/phase2-real-streaming`. Existing V1 schema, producer, event API,
streaming worker, analytics storage and dashboard modules were listed. The V1
schema explicitly permits only synthetic events. Neither Compose `ps` output
listed running services. No service was started during this contract increment.

## P2.1a — Version 2 mobile-serving event contract

Additive files only: `src/streaming/mobile_event_schema.py` and
`src/streaming/test_p2_1a_mobile_event_schema.py`. V1 files remain unchanged.
V2 uses `schema_version=2` and `origin=mobile_serving`, a fixed field allowlist,
server-generated UUID4 and canonical UTC millisecond timestamps. It covers
barcode lookup and NOVA prediction outcomes. Only confirmed catalogue hits may
include a catalogue GTIN and optional recorded NOVA. Failed lookup events omit
GTINs and labels. Predictions contain the allowed input-source enum and the
predicted NOVA group only for successful prediction outcomes. Raw ingredient
text, images, user/device/session identifiers and location are not event fields.
The origin label alone does not authenticate a device or prove consent.

Validation is offline and does not collect, publish or consume real events.
The accompanying fixtures are tests only. Target-machine verification:

```bash
python -m src.streaming.test_p2_1a_mobile_event_schema
python -m src.streaming.scan_event_schema
```

## Next increments (planned, not implemented)

- P2.1b: separate V2 Kafka topic, publisher and bounded delivery design.
- P2.1c: server-side construction from real serving outcomes, explicit opt-in,
  restricted pilot access, failure isolation, and no public client event API.
- P2.1d: Android opt-in controls (off by default), transparent disclosure, and
  consent-aware requests; no collection before opt-in or after disabling it.
- P2.1e: consenting team test on an actual phone; verify delivery and failure behavior.
- P2.2: V2 Spark processing and separate history/checkpoints/analytics storage.
- P2.3: internal aggregated dashboard and mobile Insights, with small-group
  suppression, appropriate access controls, and retention/deletion policy.

Before enabling real collection, review access, retention, consent and the
privacy implications of timestamps and catalogue identifiers; no personal
activity tracking or public small-cohort activity feed is planned. Synthetic
benchmarks must never be counted as real app activity. Existing serving remains
independent of analytics availability. No actual phone events are verified yet.

## P2.1a — Target-machine verification (2026-12-08)

User terminal output confirmed eight V2 test groups passed on the Mac and the
unchanged V1 self-test passed 12 synthetic events and 14 invalid schema cases.
Only the three expected additive files appeared in Git status.

## P2.1b — Bounded V2 Kafka delivery

Add `mobile_event_publisher.py` and its offline tests. The fixed isolated topic
`food-mobile-serving-v2` uses loopback Kafka; proposed three partitions, one
replica, 24-hour broker retention. Explicit lifecycle, lazy producer creation,
strict schema validation, nonblocking bounded 128-event queue, server UUID key,
canonical JSON, broker acknowledgements and aggregate counters. No HTTP routes
or serving hooks. Queue acceptance is not delivery confirmation. Producer waits
only on its worker thread; no application-level retry or disk spool. Overflow,
shutdown and outages may lose events; timeout may still result in delivery.
This is not durable or exactly-once telemetry. Existing V1 files unchanged.
Offline fake-producer tests do not send any events to Kafka. Target Mac tests
and actual broker topic setup are pending. No real events collected.

Before enabling collection, implement explicit opt-in and restricted access,
review data retention across all storage, and keep synthetic fixtures out of
the real topic. For the initial pilot use consenting adult team testers only.

## P2.1b — Target-machine verification

User terminal output confirmed all nine publisher test groups, all eight V2
schema groups and the unchanged V1 regression. Kafka 4.1.2 was healthy; the
isolated `food-mobile-serving-v2` topic was created and described with three
partitions, one replica and retention.ms=86400000. These are infrastructure
and offline tests, not confirmation of live event delivery.

## P2.1c — Serving integration (candidate)

The base FastAPI API version and response contracts remain unchanged. Add
server-side hooks for the existing lookup and prediction routes, mapping
only observed outcomes; no client event-submission endpoint is added. The
publisher starts only if FOOD_MOBILE_ANALYTICS_ENABLED=1 and a valid 64-character
lowercase hex FOOD_MOBILE_PILOT_TOKEN is provided at startup. Each request must
also contain exactly one X-IngrediScope-Analytics: opt-in header and exactly
one matching X-IngrediScope-Pilot-Token header. Invalid configuration or
headers disable analytics, not serving. These headers are a pilot access gate,
not verification of age, identity or informed consent. Do not embed tokens in
source, logs or APKs; do not enable real collection before adult tester consent,
restricted HTTPS access and the Android controls have been reviewed. Health,
request validation and consistency errors are excluded. Only the V2 allowlist
is submitted; unsuccessful lookups omit GTINs. Publisher errors are isolated
from the normal API results. No delivery guarantee or real events claimed.

Run offline schema, publisher, hook and serving-handler tests, then unchanged
V1 regression and ordinary serving smoke tests with analytics disabled. The
new tests use mock dependencies; real database/model and phone-to-Kafka tests
remain separate. Do not enable the pilot until P2.1d controls are complete.
Access logs may contain barcode paths; use --no-access-log for a real pilot
and review proxy logging and retention independently of analytics.

## P2.1c — Target-machine verification (2026-12-09)

User terminal output confirmed 30 new offline test groups, unchanged V1
regression, original local launcher mock tests, and all live serving smoke
checks on the Mac. Kafka end offsets were zero in all three V2 partitions
following the disabled-analytics smoke test. No actual phone events yet.

## P2.1d — Android consent and destination-bound pilot (candidate)

Add a debug-only Settings card for consenting adult testers, with explicit
session opt-in, a masked 64-character lowercase hex pilot token field, and
a disable action. No token or consent persisted; clearing or restarting the
app process resets the session. Successful server selection clears permission.
Only the existing barcode and prediction networking methods attach the two
pilot headers, on an exact trusted private HTTPS origin, with redirects off
and only approved serving paths. No headers on health checks, emulator HTTP,
other origins or release UI. No raw ingredient text or photos in analytics;
normal serving requests retain their previous payloads. Opt-in status is local,
not confirmation of server permission or delivery. Disabling prevents future
headers; an in-flight request may still arrive. The pilot is not an age or
identity verification system. Do not collect from minors; use adult consent
and restricted access, check retention/deletion and access logs before real
collection. Kafka retention is configured to 24 hours, not an exact deletion
deadline. No V2 Spark consumer or persistent analytics store yet.

Five pure JVM test groups exercised consent, destination, routes, token format
and disable/new-session behavior offline without contacting services. Full
Android Gradle tests, APK build and UI/device checks remain pending. No live
telemetry is enabled by this installer; keep the server disabled for P2.1d.

## P2.1d — Target-machine verification (2026-12-10)

The initial installer guard rejected a missing network test directory; creating
that directory resolved the destination issue. Gradle's automatic JDK 25
acquisition failed, then the local Temurin JDK 25 was selected. User output
confirmed the targeted PilotSessionTest task and full debug unit-test/build
commands succeeded. JDK 17 remains installed for Spark. A device screenshot
shows the research disclosure and analytics-off state in the light theme.
All three real-topic end offsets remained zero. Dark-theme and phone barcode,
manual prediction and OCR regression checks are not yet explicitly confirmed.

## P2.1e — Controlled live broker verification

User output confirmed Kafka client 2.16.2 and healthy PostgreSQL and Kafka.
Three controlled V2 fixtures were queued and acknowledged, with zero
unconfirmed, dropped, rejected or pending events. Exact consumer payload and
UUID-key readback passed on food-mobile-test-8d210a1edd09. Real topic offsets
were still 0/0/0. This is a live broker round-trip of fixtures, not proof of
actual phone event collection or of general delivery reliability. Actual
consenting adult phone verification remains pending. Keep collection disabled.

## P2.2a — V2 Spark validation (candidate)

Add a separate strict V2 validation module and an isolated Spark/Kafka test.
Reject null/empty/oversized payloads, malformed UTF-8 or JSON, duplicate JSON
properties, nonfinite constants, invalid schema combinations and mismatched
Kafka keys. Retain only Kafka coordinates, reason, and allowlisted canonical
JSON, event ID and time for valid rows. Rejected raw bytes are not persisted
by Spark (test Kafka retains fixtures temporarily). Use a fresh test-only topic
with 3 partitions, 1 replica, one-hour configured message retention and 12
controlled deliveries: 4 valid including 1 repeated event, 8 rejected. The
second AvailableNow drain reuses its temporary checkpoint, expects zero new
input and exact unchanged Parquet readback. This tests offset replay, not
logical event deduplication or restart recovery under failure. Temporary Spark
files are removed on normal completion. No real topic subscription, PostgreSQL
writes or synthetic V1 modifications. Five offline validation groups passed
in the assistant's environment; live Spark/Kafka execution remains pending.

## P2.2a — Target-machine verification (2026-12-10)

Android Studio changed only its local JDK preference in tracked misc.xml;
user backed it up and restored the tracked version. All five offline tests
passed. Spark 4.1.4 with Java 17 processed 12 fixture deliveries on
food-mobile-test-p22a-d0605a7bb1be: 4 valid, 3 invalid JSON, 2 invalid schema,
2 invalid payload size and 1 key mismatch. Exact coordinates and rejected-data
redaction passed; second drain reused checkpoint and consumed zero records.
No live activity consumed.

## P2.2b — Bounded logical deduplication (candidate)

Use Spark batch grouping on cumulative checkpointed validation Parquet, with
an independent bounded reference oracle (10,000 input rows maximum). Identical
UUID/payload repeats count once; conflicting UUIDs fail closed before downstream
output. Fresh fixture-only Kafka topic: first wave 12 deliveries / 3 unique /
1 duplicate; second wave adds a retry and a new event (14 total / 4 unique /
2 duplicates); no-input checkpoint drain must preserve the result; final wave
adds a conflicting UUID and must fail. No history sink, real-topic subscription,
PostgreSQL writes or V1 changes. Temporary checkpoints are not durable production
storage. Live Mac verification pending. Keep analytics disabled.

## P2.2b — Target-machine verification (2026-12-10)

Six deduplication and five validation tests passed on the Mac. Live Spark
fixture topic food-mobile-test-p22a-c631a6e2ebd4 produced wave 1 metrics
12 received / 8 rejected / 4 valid / 3 unique / 1 duplicate; wave 2 metrics
14 / 8 / 6 / 4 / 2. No-input checkpoint drain was unchanged; conflicting
UUID rejected with no downstream output. Real topic offsets 0/0/0; git diff
--check clean. Actual phone telemetry remains pending.

## P2.2c — Persistent fixture history (candidate)

Persist typed V2 unique-event Parquet snapshots in an ignored fixture-only
local directory, using numbered revisions, a single-writer advisory lock,
staged readback and same-filesystem directory rename. Manifest records topic,
revision, cumulative offsets/counts, source and history SHA-256. Verify all
prior snapshots and input prefixes before publication; identical input is a
no-op. Test 3 then 4 unique events, no extra revision on no-input drain, and
no new revision after conflict. Each revision is a complete snapshot, not an
append-only table; readers must select one revision, never union snapshots.
Local fixtures and checkpoints remain on disk for inspection; no real-topic
subscription or PostgreSQL writes. Bounded 10,000-record pilot, no guarantee
of power-loss durability, external tamper resistance or failure recovery.
Six offline tests passed in assistant environment; live Spark pending.
Keep actual collection disabled; retention and deletion controls must be
reviewed before enabling any adult pilot persistence.

## P2.2c — Target-machine verification (2026-12-10)

Initial installer contained duplicate earlier definitions; corrected installer
passed safety check, installation and six offline tests. Spark 4.1.4 / Java 17
on fixture topic food-mobile-test-p22a-052765c621fb persisted revisions with
3 then 4 unique events; no-input drain created no revision. A later conflicting
UUID blocked publication and both existing snapshots passed readback. Generated
fixture history remains on disk. No actual activity consumed.

## P2.2d — Five-minute UTC snapshot aggregation (candidate)

Read explicit verified fixture-only history revisions, not a union of revisions.
Build bounded Spark event-time windows from canonical verified events and compare
all output rows to an independent Python reference. Metrics: request volume,
lookup/prediction statuses, recorded and predicted NOVA separately, input source.
Unknown recorded NOVA is explicit; needs-review is not a predicted class. Return
aggregate counts with source revision/hash, no raw event IDs or product codes.
Test both previously published P2.2c snapshots (the subsequent conflicting input
is NOT cleared or processed), repeat read, deterministic boundary and empty cases.
No Kafka subscription, new history, PostgreSQL writes or public dashboard output.
Five-minute bins are a fixture test choice, not approved disclosure granularity.
Actual activity remains disabled; privacy review, retention and suppression are
required before any real aggregate publication. Snapshot recomputation is not
continuous event-time streaming or finalized watermarked windows.

## P2.2d — Target-machine verification (2026-12-10)

All 23 offline test groups across P2.2a–d passed. Spark aggregation from
fixture topic food-mobile-test-p22a-052765c621fb produced revision 1: 3 requests,
2 lookups, 1 found, 1 prediction, 1 predicted, 1 manual, 0 OCR; revision 2:
4 requests, 2 lookups, 1 found, 2 predictions, 2 predicted, 1 manual, 1 OCR.
Repeated read matched, UTC boundary/unknown NOVA/needs-review checks and empty
history passed. Actual topic offsets 0/0/0; fixture directory ignored; git diff
--check clean. These are fixture outcomes, not classifier accuracy or diets.

## P2.2e — Isolated PostgreSQL fixture aggregate storage (candidate)

Export exactly two verified fixture snapshots with Spark and independent oracle;
validate allowlisted metrics/categories, canonical UTC windows, unique sorted
keys, per-window reconciliation, totals, bounds and SHA-256 fingerprints before
publication. Export is ignored and immutable on repeat. Separate local schema
analytics_v2_fixture contains snapshots and window_counts; insert only with
transaction-scoped lock, exact readback, conflict refusal, and repeat no-op.
A forced rollback test uses a separate random fixture identity; verify both
committed revisions in a fresh read-only transaction. No catalogue or V1 table
writes, no real-topic subscription or raw events, no grant/credential changes.
Existing local administrator is used for fixture provisioning/publication only;
restricted writer/reader, ACL audit, real-data suppression and retention,
continuous worker and crash recovery are pending. A checksum is not an
authentication mechanism. Do not combine cumulative revisions. Eight offline
tests passed in assistant environment; actual Spark export and PostgreSQL tests
pending on Mac. Keep real analytics disabled.

## P2.2e — Target-machine verification (2026-12-10)

31 offline regression tests passed. Spark exported two verified fixture
revisions for food-mobile-test-p22a-052765c621fb. PostgreSQL inserted 9 and
14 aggregate rows, exact readback passed, repeat publication was a no-op,
conflicting revision refused, forced rollback left no rows and prior revisions
remained unchanged. Real topic offsets 0/0/0; git diff --check clean.

## P2.2f — Bounded fixture orchestration and recovery (candidate)

Use fresh fixture Kafka topic, isolated ignored local checkpoint and history,
AvailableNow Spark drains, checked immutable history, independently verified
aggregate snapshots and a separate integration-environment database process.
Publish all missing snapshots in one transaction, verify existing snapshots
without overwriting. Test deliberate stage-boundary exits after history commit
and after database commit, each followed by a fresh Spark process and no-input
recovery. Final conflicting UUID must prevent downstream publication. This
is a fixture-only orchestrated recovery test, not a continuous worker or
proof of arbitrary crash/power-loss recovery. Existing local admin remains
fixture-only; no role/grant or real topic changes. Seven offline tests verified
in assistant environment; live target execution pending. Real activity
remains disabled; retention, deletion, disclosure and restricted access pending.

## P2.2f — Target-machine verification (2026-12-10)

38 offline tests passed. Fixture food-mobile-test-p22a-02901dc5abe3
recovered after history commit (revision 1, inserted 1, new input 0) and
after database commit (revision 2, inserted 0, new input 0). Conflicting UUID
blocked; both DB revisions unchanged. Real topic offsets 0/0/0; Git diff
check clean. These are controlled stage-boundary recovery checks only.

## P2.3a — Local fixture dashboard (candidate)

Separate Streamlit entrypoint, read-only dedicated fixture role, latest
revision per selected topic, verified aggregate readback, no event payloads.
Local ignored mode-0600 credential created explicitly using existing local
admin; no resets or V1 grants changed. Verify table and column privileges
and deny UPDATE before dashboard use. Display request totals, lookup and
prediction completion, input sources, UTC windows, distinct recorded and
predicted NOVA groups. No model-accuracy or personal-health inference.
No real-data reader or telemetry; loopback only, manual refresh, no cache.
Target-machine role provisioning, database verification and UI testing
remain pending.

## P2.3a — Target-machine verification (2026-12-10)

Eight offline dashboard tests passed. Dedicated fixture reader provisioned;
scoped permissions verified and UPDATE denied in integration and dashboard
virtual environments. Two latest fixture snapshots verified. Streamlit
1.67.0 and Psycopg 3.3.9 confirmed. Dashboard rendered revision 2 with 4
requests, 50% catalogue lookup success, 100% prediction completion and 1
OCR request; user checklist 10/10. UTC axis labels could be shortened.

## P2.3b — Fixture Insights endpoint (candidate)

GET /insights/fixture, disabled unless FOOD_FIXTURE_INSIGHTS_ENABLED=1.
Uses dedicated fixture reader, checks role privileges, repeatable-read
read-only transaction, latest committed snapshot and aggregate integrity.
Prefers known demonstration fixture, otherwise first lexicographic fixture.
No topic parameter, raw events, event timestamps, product codes, credentials,
telemetry hooks or database writes. Response is bounded aggregate summary
with explicit development_fixture source, separate recorded/predicted NOVA,
null rates for zero denominators, and Cache-Control: no-store. Returns 404
when disabled or empty, 503 with redacted error when verification fails.
No change to barcode/prediction behavior or existing Android sources.
Private development serving only; flag is not authentication. Actual mobile
telemetry, production retention and privacy suppression remain disabled/pending.
Ten offline endpoint tests; target API registration and live tests pending.

## P2.3b verification and P2.3c — Android fixture Insights (candidate)
Live enabled API returned the known fixture revision 2: requests 4, lookups 2,
found 1, predictions 2, predicted 2, manual 1, OCR 1. Five serving-hook
tests and eight backend smoke checks passed; real-topic offsets 0/0/0;
Git diff --check clean. Disabled API and ten endpoint tests not supplied
in this run. Earlier dashboard screenshot verifies the displayed metrics,
not all ten checklist actions.

P2.3c adds a debug-only separate card to the existing scrollable Insights
layout; preserves local Room statistics. Explicit refresh only, private
configured HTTPS origin, no opt-in headers, redirects, caching or local
response persistence. Aggregate fixture model validates counts/rates and
separate NOVA populations. Six pure Kotlin model/destination test methods
passed with minimal JVM assertion stubs; Android Gradle, JSON decoding and
device integration pending. Baseline layout and fragment not available in
assistant environment; installer requires supported anchors and exact
Git baseline, otherwise aborts before modifying files. No real telemetry.

P2.3c installer correction: user supplied exact InsightsFragment and XML.
Bind the fixture card immediately after FragmentInsightsBinding.bind(view),
before the local stats collector. Static tests verify the reviewed fragment
and placement outside the Room-controlled localAnalysisSection. Android
Gradle and device verification remain pending.

## P2.3c — Android build verification and card placement
The corrected installer applied successfully. Targeted FixtureInsightsModelTest
and complete testDebugUnitTest / assembleDebug tasks passed on the Mac with
JDK 25. Device API retrieval is not yet verified. The original fixture card
was appended after local statistics; move it to the beginning of the same
scroll container, before the original local intro, with an explicit include
ID matching its root. No changes to the existing local stats, analytics
consent, networking or backend. Keep real analytics disabled.

## P2.3.1 — Supervised fixture demonstration startup (candidate)
Android fixture retrieval was verified on the physical device: revision 2,
4 unique requests, 50% lookup success, 100% prediction completion and 1 OCR
request, matching the Streamlit fixture dashboard. Local statistics remained
visible. A subsequent startup returned fixture_disabled (HTTP 404); explicitly
enabling fixture Insights and restoring private Serve resolved retrieval.
The launcher now starts loopback Uvicorn directly with access logging disabled,
forces real analytics off and removes the pilot credential from the child
environment, enables fixture Insights, and checks fixture readiness locally and
through private HTTPS. Existing process ownership, private foreground Serve,
PostgreSQL cleanup and stop safeguards remain in place. This requires a verified
fixture snapshot and provisioned reader. Launcher live startup/shutdown still
requires Mac verification. No actual mobile telemetry was enabled or verified.

## P2.3.2 — Fixture Insights presentation (candidate)
P2.3.1 launcher live startup verified on Mac: PostgreSQL healthy, model loaded
on MPS, catalogue and synthetic prediction checks passed, local and private
HTTPS fixture Insights ready, research analytics explicitly off. User confirmed
working. Shutdown verification remains pending. The earlier Android screenshot
verified revision 2 and all displayed fixture aggregates.
P2.3.2 improves metric typography, separates request and NOVA counts into
labeled rows with proportional bars, and adds a device-local heading. Bars use
all unique requests, found catalogue lookups, or successful predictions as
appropriate; empty denominators yield zero-length bars. Recorded unknown is
retained. No change to API, networking, storage, privacy or refresh behavior.
Android compilation and rendering remain pending. Fixture-only statistics do
not describe food consumption or model accuracy.

## P2.3.2b — Automatic fixture Insights loading (candidate)
P2.3.2 rendered successfully on the phone after manual refresh: the supplied
screenshot confirms revision 2, all four KPIs and the 12 distribution rows.
The UI previously hid its data section until a successful response. The new
view-scoped state keeps the layout visible with unknown-value placeholders,
loads once on first resume or a changed private backend, prevents concurrent
manual refresh, and retains the last verified same-origin snapshot on refresh
failure with an explicit stale label. No persisted cache, polling or analytics
opt-in headers. Changing origin clears previous data. Equal-height KPI pairs
use flexible heights. Device-local statistics and API contracts unchanged.
Android compilation, lifecycle/device behavior and dark theme checks pending.

## P2.3.3 — Compact Settings sections (candidate)
P2.3.2b: phone screenshot confirmed equal-height KPI pairs, visible placeholders
and stable offline layout; user subsequently confirmed automatic fixture loading.
Settings keeps all original controls and their bindings, but groups the details
of existing cards into collapsed-by-default sections with explicit Show/Hide
controls. The research status and Disable analytics control stay outside the
collapsed content. The full adult-only disclosure remains above the consent and
credential controls; no automatic enablement or new collection is introduced.
Original card-level visibility gates and all local-data confirmation handlers
are retained. Section expansion is view-local and resets on recreation.
Static structural checks passed; Gradle and on-device interaction tests pending.


## P2.3.5 - Consolidated Milestone Verification

### Completed implementations

- V2 mobile event contract and bounded Kafka publisher.
- FastAPI event integration and optional adult research controls.
- Spark validation, deduplication and checkpoint reuse.
- Immutable Parquet historical revisions.
- Five-minute UTC aggregate windows.
- Transactional PostgreSQL aggregate storage.
- Cross-process recovery and conflict detection.
- Read-only Streamlit analytics dashboard.
- Fixture Insights API and Android integration.
- Supervised single-command private HTTPS startup.
- Automatic Insights loading and offline UI states.
- Compact expandable Android Settings.

### Final verification

- Combined V2 Python regression suite passed.
- V1 event-schema regression passed.
- Phone demonstration launcher self-tests passed.
- Android unit tests and debug APK build passed.
- Backend catalogue and inference smoke checks passed.
- Restricted PostgreSQL reader verified.
- Android and Streamlit fixture statistics matched.
- Real mobile Kafka topic offsets remained 0/0/0.

### Scope and limitations

The streaming pipeline has been verified using controlled
development fixtures. Actual mobile telemetry remains disabled.

Production retention, privacy suppression, continuous processing,
adult-pilot validation and remaining physical-device regression
checks are not yet fully verified.

The completed fixture milestone is ready for feature-branch
version control and team review.

### Next development milestone

P2.4 - Food Explorer and catalogue search.

## P2.4a–c — Food Explorer: catalogue audit, search indexes and candidate API

Baseline: merge commit `0415ac3`; branch `feature/phase2-food-explorer`.

The catalogue exposes 25 columns, including name, brand, recorded NOVA, India
source tagging and obsolete status; no category column exists. PostgreSQL
`reltuples` estimated 4,693,098 rows. The repeatable 9,019-row block sample had
8,492 named, 5,722 branded, 2,174 known-NOVA, 34 India-tagged and zero obsolete
records. These are sample results, not exact full-catalogue coverage.

The user verified pg_trgm 1.6 and two valid partial GIN indexes, excluding
obsolete records. Name index 276 MB; brand index 116 MB; total catalogue
6,874 -> 7,266 MB (392 MB overhead). Single-run SQL execution milliseconds:

| Search | Before | After |
|---|---:|---:|
| Milk/name | 4.880 | 3.940 |
| Nestle/brand | 140.179 | 194.486 |
| Cardamom/combined | 155.379 | 57.184 |
| Expected no match | not measured | 2.231 |

Cardamom used both GIN indexes; Milk retained the primary-key scan. Nestle
regressed on the first indexed measurement, so repeated benchmarks are needed.
No claim of universal speedup or measured API latency yet.

P2.4c candidate: GET /search/products with literal substring matching, scope,
optional recorded NOVA and India-tagged filters, bounded keyset pagination in
record_id order, 20 default/50 maximum rows, and a 2.5-second SQL statement
timeout. Uses the existing restricted connection pool, no writes, no research
telemetry. Search summaries bound name and brand fields to 300 characters;
known conflicting GTINs are flagged rather than resolved. Existing barcode
lookup remains authoritative for detail retrieval. Categories, accent folding,
fuzzy ranking, cursor binding and Android UI remain pending. Pagination is
stable for an unchanged catalogue, not a cross-request database snapshot.

Candidate offline tests cover SQL construction and mock-pool HTTP behavior;
actual PostgreSQL execution and end-to-end regression are pending.

## P2.4c live verification and P2.4d candidate checks

User verified all ten P2.4c offline tests and six live HTTP search scenarios:
name, brand, combined, India-tagged plus recorded NOVA, no-match and invalid
short query (HTTP 400). The existing serving smoke suite and private HTTPS
launcher status passed. No search telemetry is collected.

P2.4d adds a local HTTP regression verifier, without changing search behavior.
It checks three five-row pages against one fifteen-row reference for four
query configurations, cursor progression, repeated pages, terminal pages,
invalid parameters, summary/detail consistency, and five measured HTTP
requests per query after one warmup. Seven offline verifier tests passed in
the development harness. Live P2.4d checks remain pending. Keyset pagination
assumes unchanged catalogue contents and the same filters between requests;
raw record-ID cursors are not bound to a query. No category metadata or
accent folding is implemented. Latency samples are not load tests.

## P2.4d live results and P2.4e.1 Android search foundation

P2.4d: user verified all seven offline tests and live HTTP checks. Each of
four query configurations reconciled three five-record pages against one
fifteen-record page. Repeat, empty/terminal pages, invalid parameters and
summary/detail identity checks passed. One warmup plus five local requests
per configuration gave median/min/max milliseconds:

| Search | Median | Min | Max |
|---|---:|---:|---:|
| Name | 2.19 | 2.12 | 2.64 |
| Brand | 4.57 | 4.47 | 5.40 |
| Combined | 4.53 | 4.34 | 4.77 |
| India + NOVA | 86.38 | 84.93 | 107.20 |
| No match | 2.15 | 1.80 | 3.28 |

These are warmed local samples, not phone/network or concurrency benchmarks.
The documentation whitespace warning was resolved.

P2.4e.1 candidate: Android private HTTPS client and view-scoped search state.
Literal query parameters are URL encoded; responses are size bounded and
validated for summary shape, ordering, cursor progression and filters. Nullable
metadata and barcode conflicts are preserved. State rejects obsolete tickets,
prevents overlapping next-page requests and caps loaded results at 500. No
search telemetry, pilot headers, persistent query cache, or automatic polling.
Seven pure Kotlin model/state test methods passed in a JVM assertion harness;
network client compiled against JSON/ScopeOrigin stubs and JVM coroutines.
Actual Android compilation, JSON parsing, HTTPS retrieval, UI and navigation
integration remain pending. Private HTTPS is deliberately required for this
initial client. Existing Android screens and backend are unchanged.

## P2.4e.1 verified build and P2.4e.2 Food Explorer UI

The user confirmed successful targeted ExplorerSearchModelTest and full
Android unit-test/debug APK builds using JDK 25. The existing Home and
navigation sources were supplied. P2.4e.2 adds a Home shortcut and a secondary
Food Explorer destination, preserving the five existing bottom tabs and Back
navigation. Search and Load more use the existing private HTTPS client and
view-scoped pagination state; filters are collapsible and changes invalidate
previous results. Results use a recycled ListView. Missing metadata and barcode
ambiguity are labeled; tapping a record shows only a catalogue summary, not
an authoritative detail lookup. No personal search history, telemetry or
persistent cache is added. Actual Gradle compilation and device UI/HTTPS
verification of this increment are pending. Full product detail integration,
category metadata and final regression testing remain separate tasks.

## P2.4e.2 build and device evidence; P2.4e.3 layout refinement

User confirmed Gradle unit tests and debug build, APK installation and visible
Home shortcut, Explorer initial state and real 20-record Ghee search. The
screenshots show existing bottom tabs and correct missing metadata labels.
Other device cases (pagination, filter changes, errors, dark mode) are pending.

P2.4e.3 candidate: compact Home tagline, prominent Explorer entry, activity
counts below quick actions, concise on-demand data-use disclosure; outlined
Material search field, compact filters with active count, contextual empty
state, compact recycled rows and visible end-of-results status. Recorded NOVA
and source-tag meaning remain accessible through an info dialog. Existing
colors, navigation destinations, explicit search, query validation, private
HTTPS, pagination, barcode ambiguity and telemetry behavior are preserved.
No new dependencies, backend changes, search history or personal data capture.
Android compilation, device appearance and remaining regressions are pending.
Other screens require a separate source/layout audit before edits.

## P2.4e.3b — Home quick-action hierarchy

The user confirmed the compact Home redesign visually and requested removal of
redundant History navigation. This candidate keeps the two primary action cards,
uses a compact full-width Saved products row, and removes the Home History tile.
History remains in the bottom navigation. Existing aggregate activity counts,
Food Explorer, data-use disclosure, colors, and navigation destinations remain.
No new history preview or data collection is introduced. Compact spacing and
initial ScrollView focus handling address a reported clipped tagline; the exact
cause of clipping has not been established. Device verification remains pending.

## P2.4e.4 — Scan and ingredient analysis layout refinement

Home quick-action refinement visually confirmed by the user: tagline no longer
clipped in the supplied screenshot, History tile removed, compact Saved products
row and activity counts visible. This does not establish all device regressions.

Scan: compact camera action, outlined manual barcode entry, contextual Food Explorer
shortcut. Existing barcode validation, scan saving and catalogue result panels retained.
Ingredient analysis: grouped camera/gallery actions, outlined ingredient editor,
OCR review tools adjacent to the editor, concise AI submission notice and clearer
secondary draft action. Existing review confirmation, permission handling, OCR
processing, inference, save/delete logic and result panels remain unchanged.
No new data collection, backend changes or theme changes. No new dependencies.
Installer structural checks passed; Android Gradle and device verification pending.

## P2.4e.5 — History and Saved products layout refinement

Scan and Ingredient Analysis initial layouts visually accepted by the user in
supplied screenshots. Camera, OCR, inference and other functional device checks
remain pending; screenshots do not establish those regressions.

History: compact existing two-tab selector, live counts for the selected list,
shorter empty states and tighter spacing. Existing shared record row adapter,
scan/note opening and deletion behavior retained.
Saved products: outlined search with clear action, visible/total count, Add product
beside the count, compact existing product cards with labelled comparison selection,
and a single bottom Compare action with selection guidance. Compare disabled when
list data is loading or failed. Existing Room queries, favorite/delete confirmation,
editor navigation and two-product comparison retained. No new telemetry, database
changes, dependencies or colors. Structural checks passed; Android build and
functional/visual verification pending.

## P2.4e.5b — Compact History rows

Saved products layout visually accepted by the user; History list identified as
too crowded in the supplied screenshots. History now uses a dedicated flat list
with subtle dividers, compact metadata, one barcode when the entered value equals
the canonical GTIN, and a per-record overflow menu for the existing confirmed
delete action. Different original barcodes remain visible. Scan and note types
travel with their IDs for opening and deleting, including during list updates.
Existing shared adapter, Saved products, navigation, Room and backend are unchanged.
No new tracking or colors. Android build, visual and functional checks pending.

## P2.4e.6 — Compact Insights and grouped Settings

The user visually accepted the Saved products layout and the revised flat
History list. Those screenshots establish appearance, not full functional
regression coverage.

Insights prioritizes device-local activity using four real count tiles:
scans, notes, saved products and favorites. Detailed scan counts and the
existing local analysis distribution remain available in a collapsed activity
breakdown. Debug fixture analytics remains separate, with its original
synthetic-data disclosure, revision/status, refresh and four metrics.
Request, recorded NOVA and predicted NOVA charts expand independently.
Existing fixture retrieval, lifecycle, stale/offline handling and aggregation
logic are unchanged. Prediction completion is not model accuracy.

Settings groups appearance, backend connection, privacy, local storage and
about into compact rows with icons and expandable bodies. The existing
adult-only research card remains intact and separate, with its disable
control and status visible when the card is available. Privacy and server
connection descriptions now explicitly cover Food Explorer query text and
filters. Theme controls, connection verification, deletion confirmation,
research eligibility and all underlying data behavior are unchanged.

No new colors, dependencies, telemetry, backend requests or persistent
preferences. The research analytics pipeline remains fixture-only for
development verification; real telemetry must stay off. Structural checks
and simulated installer tests passed; Android build, visual verification,
expanded chart values, settings behavior and dark-mode checks pending.

## P2.4e.6 visual acceptance and P2.4f.1 detail contract audit

The user accepted the new Insights and Settings screenshots. Insights shows
local activity counts and collapsed breakdowns; the fixture panel displays
unavailable placeholders because a private HTTPS development backend is not
selected in the shown emulator. This is not evidence of live fixture retrieval.
Settings shows grouped rows and research analytics off. Expanded states,
dark mode, remaining functional device checks and final Gradle regression
remain to be verified. The eight-screen UI redesign has been visually accepted
at the milestone level, with remaining behavior checks explicitly pending.

P2.4f.1 reuses the existing read-only barcode endpoint as the authoritative
source of detail records. No new serving endpoint, database schema, or Android
changes are introduced. The local HTTP verifier samples fixed catalogue queries,
compares search summaries to detail record IDs and canonical barcodes, checks
conflict rejection when encountered, preserves null fields, and reports the
shape of structured catalogue metadata without interpreting nutrient units or
allergen absence. Seven offline verifier tests passed. Live metadata verification
is pending. No pilot opt-in headers, user history, or search telemetry are used.
A dedicated detail screen with bounded parsing and explicit user actions follows
once the actual response formats have been verified.

## P2.4f.1 live results and P2.4f.2 Android detail foundation

The uploaded PRODUCT_DETAILS_AUDIT.txt reports 15 singleton detail identities
verified and zero conflicting summaries checked. Missing and empty metadata
were observed; arrays of tags, structured ingredient objects and nutrient
objects, and checked source comparisons were observed. This audit verifies
shape and identity, not nutrient units, allergen absence or formulation identity.

P2.4f.2 adds a private HTTPS detail client and typed Android models without
changing the existing endpoint or navigation. Selected record ID, canonical
GTIN, singleton count and active status are checked; known conflicting summaries
are rejected and HTTP 409 is handled. Missing, empty and malformed tag/nutrient
arrays remain distinct. Nutrient source fields and measurement bases remain
separate; no unit conversions or health scoring are performed. Structured
ingredient tree rendering is deferred. Requests are bounded and omit pilot
headers; no persistent cache or search telemetry is introduced. Five pure
model tests ran in a local JVM harness; client compilation used JSON and origin
stubs, not Android's actual parser. Gradle and live device retrieval are pending.

## P2.4f.2 build verification and P2.4f.3 dedicated details

The user reported all seven P2.4f.1 offline tests passing, the targeted
ExplorerDetailModelTest Gradle build passing, and the full Android unit-test
and debug APK build passing. Live Android retrieval remains pending.

P2.4f.3 adds a read-only secondary product-detail destination. The selected
record ID, GTIN and configured private HTTPS origin are retained for identity
verification. Known ambiguous search results are blocked without requesting
details. Missing data, ambiguous responses, stale identity and unavailable
backend states are distinguished. Original nutrient fields and their source
units/bases are shown without conversions; empty tags do not prove absence.
Details are organized into expandable nutrition, allergens/traces, additives,
quantity/serving and source sections. Checked USDA links are not treated as
proof of identical formulations. The Explorer retains the current submitted
query, loaded pages and scroll position in fragment memory for Back navigation
when the origin remains unchanged; no persistent search history is added.
Saving and AI analysis actions are deferred to P2.4f.4. No backend or database
change, new telemetry, or theme change is introduced. Installer structural
checks and simulated repository installation are performed separately; actual
Android build, retrieval, back navigation and device rendering are pending.

## P2.4f.3b - Android resource-name collision correction

The first P2.4f.3 Android build failed in packageDebugResources and
mergeDebugResources because the new explorer_detail_strings.xml defined
`detail_original` (Original ingredient text), already defined by the existing
strings.xml (Original barcode). The correction renames only the new resource
to `explorer_detail_original_ingredients` and updates its Kotlin reference.
The existing barcode screen's resource is retained. The installer checks the
new detail string names against the default Android values resources in
available source sets. No backend, database, navigation, theme or telemetry
changes are introduced. Gradle rebuild and live detail verification remain
pending; a successful repair must be confirmed by the next build.

## P2.4f.3b verification and P2.4f.4 catalogue actions

The user reported a successful corrected Gradle unit-test/build/install run.
Device screenshots show Clarified Butter Ghee details retrieved with GTIN,
recorded NOVA and ingredient text, and the Explorer query and loaded results
visible after Back. Expanded metadata and other functional cases remain pending.
The Explorer ListView now reserves a 10dp end gutter for its 3dp vertical
scrollbar rather than drawing it over the result cards; scrolling and pagination
logic are unchanged. Device verification of the gutter remains pending.

P2.4f.4 adds explicit local catalogue save via the same CatalogueSave helper
used by Scan, and a shortcut into the existing ingredient editor. Save is
available only after a verified singleton detail response, with duplicate/
enrichment outcomes, error and retry handling. Only existing saved-product
fields are stored; no full nutrient metadata is persisted by this change.
Ingredient handoff uses English text when available, otherwise original text,
with the existing 4000-character bound and a manual-entry fallback. It does
not request prediction automatically or mark ingredients reviewed. No backend,
Room schema, theme, research telemetry or search history changes are introduced.
Gradle and live device verification of both actions remain pending.

## P2.4f.4b - Explorer scrollbar edge correction

Device screenshots confirm the detail action buttons render, including the
manual ingredient-entry fallback for missing catalogue ingredients. The first
scrollbar adjustment did not resolve the overlap: insideOverlay positioned
its thumb at the padded content edge. Switch to outsideOverlay and retain a
16dp end gutter with the existing 3dp scrollbar. Leave list clipping,
view IDs, search, pagination, save and analysis behavior unchanged.
Visual verification of the new gutter and remaining functional action checks
are pending. No backend or data changes.

## P2.4g - Consolidated Food Explorer verification

### Implemented scope
- Catalogue search over the existing OFF catalogue, with partial GIN trigram indexes for product names and brands; 392 MB additional index storage.
- Bounded, parameterized FastAPI search, recorded NOVA and India-tagged filters, and record-ID keyset pagination.
- Android Food Explorer, detail identity validation, expandable source metadata, local save and explicit ingredient-analysis navigation.
- UI refinement across Home, Scan, Ingredient Analysis, History, Saved products, Insights and Settings, as well as Explorer. Resource collision and scrollbar corrections are documented in earlier increments.

### Final verification evidence
- Final terminal output: 10 search unit/HTTP mock tests passed; live pagination and filter reconciliation passed (four configurations, 15 records each); terminal/empty pages and invalid requests passed.
- Live detail audit: 15 singleton records verified, zero conflicting search summaries sampled. Original barcode smoke test separately confirmed HTTP 409 for an ambiguous barcode.
- Original serving smoke checks and private HTTPS launcher status passed, including local fixture Insights.
- Full Android unit-test and debug APK assembly command succeeded.
- Developer confirmed 22/22 device checklist items passed, including save, explicit AI analysis, pagination, restored navigation, light/dark mode and analytics disabled.
- Git diff whitespace check was clean in the supplied verification output. Pre-finalization listing: 19 modified and 37 new files, 56 total.

### Final local HTTP timing (milliseconds)
One warmup and five measured requests per case, as reported by the live verifier.

| Search | Median | Min | Max |
|---|---:|---:|---:|
| Name | 2.67 | 2.33 | 3.17 |
| Brand | 4.94 | 4.62 | 7.72 |
| Combined | 4.23 | 3.78 | 4.64 |
| India + NOVA | 87.82 | 83.47 | 90.38 |
| No match | 2.02 | 1.94 | 2.14 |

### Scope and limitations
Local warmed HTTP samples are not mobile network or high-concurrency benchmarks. Device results are developer-reported, not independently reproduced. Detail samples do not establish catalogue-wide metadata quality, allergen absence, or formulation identity. Categories, accent-insensitive matching and relevance ranking remain deferred; search state is in-memory, and full nutrition metadata is not persisted in the local saved library. Recorded and predicted NOVA are processing classifications, not health scores. Real research telemetry remains disabled during development; fixture metrics are synthetic. Production readiness is outside this milestone.

### Version control and next milestone
P2.4 is ready for staged-content review, feature-branch commit, push and merge commit into main. These Git operations are pending at the time of this entry. Next: P2.5 - extended product information, beginning with a source metadata capability audit.
