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

## P2.5a - Extended metadata and source identity audit

Baseline: PR #3 merged as 912ff5e; feature/phase2-extended-product-info created from synchronized main.

### Evidence (developer-supplied local audit logs)
- Spark 4.1.4 inspected nine Parquet datasets. Original OFF schema: 111 columns; serving off_products: 25 columns, including generated record_id. Categories and image metadata are absent from the original serving projection.
- P2.5a.3 scanned 4,893,632 source records in 146.56 seconds: 4,693,098 accepted (25,070 India-tagged); 128,889 invalid check digits, 71,642 invalid format, 2 all-zero, 1 missing code.
- Accepted field coverage: category tags 1,886,696 (40.20%); food-group tags 1,478,707 (31.51%); front-image references meeting key, positive image ID/revision and 400px dimension conditions 3,487,636 (74.31%); nutrient entries 3,601,996 (76.75%); nonblank structured ingredient strings 1,280,573 (27.29%); localized ingredient text 1,280,502 (27.28%); label tags 1,264,702 (26.95%); structured packaging entries 409,573 (8.73%). Counts describe records, not unique products. Image existence and ingredient JSON validity not established by field presence.
- India-tagged subset: category tags 13,215 (52.71%), qualifying front-image references 19,214 (76.64%). USDA original headers include branded_food_category and food_category_id; coverage not yet measured.
- P2.5a.4 identity reconciliation passed in 552.39 seconds. Raw 24-field projection vs staged Parquet: zero missing/extra SHA-256 digest rows. Historical NUL correction evidence matched (product_name 3, brands 2, ingredients_raw 7, ingredients_en 5). Corrected staged projection vs live PostgreSQL: zero missing/extra digest rows. Read-only JDBC guard passed.
- 4,693,051 distinct GTINs, 47 conflict keys, 94 conflicting rows, zero conflict-count mismatches, zero null GTIN keys. 4,693,004 singleton candidates. No persistent source or database changes in audit.

### P2.5b.1 - OFF enrichment staging implementation
Introduces prepare_p25b1_off_enrichment.py. Reuses the original barcode classifier and product projection; rechecks projection multiset against staged Parquet, historical NUL counts and conflict populations. Produces only singleton keys with a corrected serving projection SHA-256 fingerprint, source code, normalized source tags, selected packaging, quantity, origin and timestamp fields, and allowlisted front-image references. Null arrays remain distinct from present empty arrays. No contributor fields, URL construction or image requests. Staging uses an ignored isolated work directory, count/coverage and digest read-back checks before publication. No PostgreSQL writes, record_id assignment, USDA extension or Android changes. Reconciliation against live serving records is required again before a later load. Metadata not captured by the original projection is not independently verified against a second source. Spark fixture and full-scale extraction results pending at implementation time. Real research telemetry remains disabled.

### P2.5b.1 - Verified execution results (2026-12-12)
Developer terminal evidence: synthetic Spark fixtures passed; Spark 4.1.4 full-scale run completed in 559.16 seconds. Source projection missing/extra digest rows 0/0; excluded 47 conflicting GTINs (94 records). Published 4,693,004 rows and distinct keys, 0 invalid identities and 0 read-back digest mismatches. Metadata coverage counts: category tags 1,886,630; food groups 1,478,653; ingredient tags 1,276,830; labels 1,264,670; packaging tags 365,998; data-quality error tags 174,032; structured packaging 409,542; front-image references 3,487,547; positive modification timestamps 4,693,004. Image availability is metadata evidence only. No database writes.

### P2.5b.2 - Serving record-ID mapping implementation
Adds prepare_p25b2_record_mapping.py. Reads the serving projection and conflict table in one read-only JDBC query, using cached driver 42.7.14, validates all serving IDs and GTIN group counts, and joins the existing enrichment with singleton records by GTIN, original code and canonical 24-field SHA-256 fingerprint. Rejects any missing, duplicate or mismatched identities; validates the mapping against all serving singleton keys and Parquet read-back. Publishes a separate ignored mapping dataset only after verification. Mapping is snapshot-specific and requires revalidation before DB loading; no metadata or catalogue modifications in PostgreSQL, no image fetches, no new research telemetry. Synthetic Spark tests and live mapping results pending.

### P2.5b.2 - Verified execution results (2026-12-12)
Developer terminal evidence: synthetic Spark tests and JDBC prerequisites passed. Live read-only Spark 4.1.4 audit completed in 232.38 seconds. Serving records and IDs 4,693,098; distinct GTINs 4,693,051; 47 conflicting keys and 94 conflicting records; zero conflict or identity errors. Published 4,693,004 unique mapped IDs and GTINs, zero invalid rows, singleton digest mismatches or read-back mismatches. No database writes. Mapping describes the audited serving snapshot and must be revalidated under lock before load.

### P2.5b.3 - USDA category enrichment implementation
Adds prepare_p25b3_usda_enrichment.py. Reuses staged curated_links only where link_status is consistent_checked_fields and record_count is 1; verifies mapping and exact selected FDC ID/GTIN plus the four linked USDA fields against usda_latest. Reads original USDA branded_food.csv and food.csv with original CSV settings; excludes duplicate or missing FDC records and original projection mismatches; retains branded_food_category and food_category_id separately with source identity. Publishes a separate ignored Parquet dataset after cardinality and digest checks. No database connection or writes; live link and mapping revalidation is required before loading. Raw category IDs are not taxonomy names, and checked links do not prove identical formulations. Synthetic tests and live extraction pending.

### P2.5b.3 - Verified execution results (2026-12-12)
Developer terminal evidence: installer checks and synthetic Spark tests passed; full Spark 4.1.4 job completed in 44.77 seconds. Staged links: 314,305 consistent_checked_fields and 53,749 missing_english_comparison (excluded). All 314,305 checked candidates verified against raw USDA source records; record IDs, GTINs and FDC IDs each unique. Branded category present for 314,195 (110 absent); food_category_id populated for 0. Zero read-back digest mismatches. No database changes. These are staged links, not proof of identical formulations; revalidate live mapping and curated links before loading.

### P2.5c.1 - Source-separated category index
Added prepare_p25c1_category_index.py. Joins verified OFF metadata to mapped record IDs on GTIN, original OFF code and serving fingerprint, validates USDA identities against the same mapping, and builds distinct record_id/namespace/category_value memberships and per-category product counts. Namespaces: off_category, off_food_group, usda_branded_category. No cross-taxonomy merging, inferred hierarchy, or translation. Exact expected staged product coverage by namespace: 1,886,630; 1,478,653; 314,195. Union coverage, membership totals, distinct values and NUL-bearing memberships measured at runtime. Writes isolated ignored Parquet memberships and categories with digest read-back verification and report. No database or network operations. Synthetic/live verification pending at installation; later live revalidation and SQL/API integration required.

### P2.5c.1 - Verified execution results (2026-12-12)
Developer terminal evidence: Spark 4.1.4 fixtures and live job passed in 87.41 seconds. Published 13,735,521 distinct memberships with zero NUL memberships and zero read-back digest mismatches. OFF categories: 10,419,769 memberships, 1,886,630 records, 122,405 values; OFF food groups: 3,001,557 memberships, 1,478,653 records, 56 values; USDA branded categories: 314,195 memberships, 314,195 records, 292 values. Union: 1,904,853 of 4,693,004 mapped records (40.59%). Categories overlap; counts are staged snapshot memberships, not live active-product counts. No database changes.

### P2.5c.2 - Browse catalogue implementation
Adds prepare_p25c2_browse_catalogue.py. Reconciles category dictionary counts against all staged memberships, rejects invalid or repeated memberships, then selects eight exact OFF food-group keys with explicit display aliases and verifies their snapshot counts. Measures the union of selected memberships and publishes a small ignored JSON catalogue with SHA-256 read-back verification and report. Shortcuts are editorial selections, not a ranking, translated taxonomy, health score or inferred hierarchy. No database writes, network calls or Android changes. Pure fixture and live Spark verification pending at installation. Live active-product counts and serving identity checks remain future work. Real research telemetry remains disabled.

### P2.5c.2 - Verified execution results (2026-12-12)
Developer terminal evidence: fixtures and Spark live verification passed in 13.33 seconds. Eight source-exact shortcuts cover 1,358,100 distinct staged records. Dictionary mismatches and duplicate memberships: zero. Browse catalogue SHA-256: e363484a6de4c7aeb10deaf6d5294232ac1a42f8eb0c460ffb49e646af50ba81. Counts overlap and include obsolete records in staged inputs.

### P2.5d.1 - Offline image candidate index
Implementation pending local Spark verification. Reuse exact OFF/mapping identities, select only standard front language keys and exact 13-digit source codes; prefer English, then lexical key and descending revision. Compute 400px URLs using the documented OFF folder/filename rule (https://openfoodfacts.github.io/openfoodfacts-server/api/how-to-download-images/). No external requests, contributor identities, database writes or research telemetry. Unsupported source codes remain unavailable until verified. Image reachability, licensing and attribution must be checked before serving.

### P2.5d.1 - Verified execution results (2026-12-12)
Developer terminal evidence: offline and Spark fixtures passed. Full mapped population 4,693,004; 3,487,547 front-reference records; 3,329,583 computed candidates, 1,205,457 without a front reference, 157,938 unsupported source codes, 26 unsupported front references. Zero read-back digest mismatches; elapsed 51.27 seconds. Candidates are not confirmed downloads. No database or network writes.

### P2.5d.2 - Bounded public image availability probe
Implementation pending developer execution. Deterministic eight-record sample restricted to existing OFF milk/dairy, cereals/potatoes and fruit/vegetable food-group memberships. Verify exact staged mapping, strict original URL and dimensions. One sequential HTTPS GET per candidate, two-second gap, no redirects, retries or credentials; cap body at 2 MiB, ten-second socket timeout. Stop on 401, 403, 429, 503 or network error. Decode JPEG in memory and check exact dimensions; no images retained. Publish only ignored audit report. No real user activity or database writes. This is not a population-wide availability estimate or a guarantee of semantic image correctness. External server receives normal request metadata. OFF images use CC BY-SA (https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/); serving remains blocked pending attribution/licence and privacy review, live identity/obsolete checks and cache policy. OFF small-download guidance: https://openfoodfacts.github.io/openfoodfacts-server/api/how-to-download-images/.

### P2.5d.2 - Verified execution results (2026-12-12)
Developer terminal evidence: all offline fixtures passed. Eight deterministic public catalogue candidates returned HTTP 200 and verified JPEG dimensions; no early stop, rate limit or retained image bytes. Latency min/median/mean/max 1.1721/2.110/3.2843/10.6216 seconds (small sample; no population inference). Socket timeout is not a total wall-clock deadline. No live obsolete or identity revalidation, no DB changes or research telemetry.

### P2.5d.3 - Bounded image cache foundation
Adds product_image_cache.py and test_p25d3_image_cache.py. Reuses D2 URL/identity and JPEG validation; injected transport only, no automatic live opener or serving route. Process-local LRU with 64 entries and 16 MiB payload cap, one-hour positive and 60-second negative TTL, single in-flight request, no queue, at least two seconds after completion between misses, five-minute cooldown after upstream blocking, server errors or network errors. No persistent files, user identifiers, access logs or telemetry. Cache keys bind record ID, GTIN, source code, fingerprint, URL, revision and dimensions. Live identity and obsolete validation, licensing/attribution, approved transport/rate limits and privacy review must precede serving; per-process caps are not global rate limits and socket timeout is not a total deadline. Twelve synthetic tests passed in the installer-authoring environment; developer-local execution pending. No Spark job or PostgreSQL writes in this increment.

### P2.5d.3 - Developer-local verification (2026-12-12)
Developer terminal evidence: exact installer guards passed; all 12 offline image-cache tests passed in 0.032 s. No live image delivery enabled. The earlier D2 probe command appears again in the terminal transcript; no additional retrieval outcome is inferred from that command alone.

### P2.5e.1 - Enrichment schema rollback rehearsal
Adds infra/migrations/p2_5e1_enrichment_schema_dry_run.sql. Proposed separate catalogue_ext schema with six tables: product_metadata (verified identity and allowlisted OFF JSONB), usda_metadata, categories, category_memberships, browse_shortcuts and image_candidates. Categories retain exact source strings and namespace; 32-byte SHA-256 category keys avoid long text index keys. Membership primary key supports category lookup and keyset record-ID pagination; reverse index supports detail lookup. Selected image reference stored without arbitrary URL. Existing catalogue tables remain unchanged. No privileges granted to food_api. SQL executes only in a rollback-only transaction with bounded lock and statement timeouts; one existing singleton record ID is used for synthetic FK tests, eight negative constraints and privilege assertions; no persistent fixtures. Local PostgreSQL execution pending. This does not prove bulk-load fitness, identity equality or live link consistency. Before loading, validate staged payload shape/NUL handling and category digest uniqueness, reconcile current live fingerprints and checked USDA links under a suitable lock, confirm storage budget and compare full counts/digests. Image delivery and API remain disabled.

### P2.5e.1 - Verified PostgreSQL schema rehearsal (2026-12-12)
Developer terminal evidence: PostgreSQL 17, expected database, role and schema guards passed; all six tables and the positive synthetic FK fixture succeeded. Eight negative integrity fixtures passed. food_api had no schema or table access. Transaction rolled back and verified catalogue_ext absent. No permanent tables or metadata rows created.

### P2.5e.2 - Bulk-load payload preparation
Adds prepare_p25e2_load_payloads.py. Revalidates exact upstream sources and reports; joins OFF metadata to the verified mapping, checks USDA identity and coverage, rederives source-separated category memberships, dictionary and eight shortcut aliases, and rederives selected image candidates. Projects six SQL-shaped Parquet datasets: product_metadata 4,693,004; usda_metadata 314,305; categories 122,753; category_memberships 13,735,521; browse_shortcuts 8; image_candidates 3,329,583; total 22,195,174. JSONB payload represented as explicit-null JSON text; SHA-256 category keys as 32-byte binary; no arbitrary image URL or contributor data included. Rejects NUL strings including nested packaging, invalid keys, duplicate keys and digest collisions. Reads back each payload using canonical multiset digests. Reports actual Parquet bytes and a JSON transport-size proxy (not PostgreSQL heap/index/WAL size). Isolated ignored output, no overwrite or DB/network writes. SQL conversion/constraint rehearsal, Docker capacity and locked live identity/checked USDA link validation still required before loading. Spark fixture and live execution pending. Research telemetry and live image serving remain disabled.

### P2.5e.2 - Verified payload preparation (2026-12-12)
Developer log: all six payloads passed synthetic Spark fixtures and full staged read-back. Rows: product_metadata 4,693,004; usda_metadata 314,305; categories 122,753; category_memberships 13,735,521; browse_shortcuts 8; image_candidates 3,329,583. Total 22,195,174. Parquet bytes 1,217,683,832; JSON transport proxy 6,099,754,322; elapsed 217.08 s. Host free 248,903,897,088 bytes after preparation; Docker reported 109G available before run. No database writes.

### P2.5e.3a - Bounded real-payload COPY rehearsal
Select up to 56 product identities (16 each from product, USDA and image payloads plus one per shortcut), include their category memberships and necessary dictionary entries. Stage typed COPY rows, convert metadata to JSONB, compare typed round-trip values, verify sampled live GTIN/code/singleton and checked USDA FDC links under SHARE locks. Roll back all tables and verify schema absent. No API grants or persistent data. Full live fingerprint and checked-link reconciliation and permanent bulk load remain pending. Local Spark/PostgreSQL execution pending.

### P2.5e.3a.1 - Permission-check correction (2026-12-12)
Developer log: first real-data rehearsal copied and verified typed round-trip for product_metadata 40, usda_metadata 16, categories 80, category_memberships 131, browse_shortcuts 8, image_candidates 19 (294 total rows). The final privilege query failed with relation catalogue_ext.products does not exist. Constructing a relation name from pg_tables rows is unsafe because SQL predicate evaluation order is not guaranteed. Replace the name-based table privilege check with pg_class relation OIDs joined to pg_namespace; preserve the schema USAGE/CREATE checks and all table privileges checked previously. No schema, COPY, identity, or transaction logic changed. ON_ERROR_STOP terminated the psql session before the explicit rollback confirmation; the uncommitted transaction is expected to have been rolled back on disconnect. Check schema absence explicitly and repeat the bounded rehearsal. Corrected live execution and explicit rollback verification pending. Full-scale loading remains pending.

## P2.5e.3b - Full transactional enrichment load

### Verified P2.5e.3a evidence (developer-supplied local log)
- Corrected OID privilege query passed; 294 real sampled rows across six tables completed typed COPY/round-trip (40 product, 16 USDA, 80 categories, 131 memberships, 8 shortcuts, 19 images). Sample identities and USDA links passed; food_api denied access; rollback confirmed. Elapsed 8.0 s.

### Implementation (full execution pending)
- Reconcile all six staged payloads against prior enrichment datasets and serialize with the tested COPY codec into temporary local files.
- Use one PostgreSQL transaction, hold SHARE locks on all three original catalogue tables during a full Spark JDBC fingerprint and curated-link audit, then load six constrained tables. Verify counts, relationships, category frequencies and API access denial before explicit COMMIT. No grants, image requests or research telemetry.
- Verify post-commit counts and publish an ignored load receipt. No full SQL content read-back digest in this increment; future performance and read-back audits remain separate. No automatic deletion or replacement of an existing schema. If commit status is uncertain, inspect DB before rerunning.

## P2.5e.4 - Enrichment database storage and query performance

### Verified P2.5e.3b evidence (developer-supplied local log)
- Full transactional COPY committed 22,195,174 rows across six tables: product_metadata 4,693,004; usda_metadata 314,305; categories 122,753; category_memberships 13,735,521; browse_shortcuts 8; image_candidates 3,329,583.
- All 4,693,004 singleton fingerprints and 368,054 curated links reconciled under lock with zero digest mismatches; 47 conflict keys/94 rows excluded. All six row counts, relationships, category frequencies and API access denial verified. ANALYZE and explicit COMMIT succeeded.
- Elapsed 2697.63 seconds; Docker free bytes afterward 107,466,264,576. Direct typed COPY; no separate full SQL read-back digest. Later base changes require revalidation. No API grants, image requests or real telemetry.

### P2.5e.4 implementation
- Read-only repeatable-read PostgreSQL benchmark checks committed counts, denied serving-role access, valid indexes and per-table/schema storage. Seven query shapes: enriched detail, product category lookup, browse shortcuts, first page, keyset page, name filter and India/NOVA filter. One warmup and three measured EXPLAIN ANALYZE runs per shape; actual timing results pending local execution. Snapshot counts are not active-filter counts. No grants or schema/data modifications.

## P2.5e.4a — Category filter index rehearsal

P2.5e.4 completed successfully (developer terminal log). The supplied category + India + recorded NOVA runs were 1400.196, 564.853 and 581.016 ms, median 581.016 ms, above the 300 ms design target. The execution plan examined about 67.5k category memberships using repeated product primary-key lookups. Other benchmark timings and full table storage were not supplied yet. Test a partial B-tree on (recorded_nova, record_id) for active India-tagged rows, using unchanged category query semantics and first/next page equivalence. One warmup and three measured runs per page before/after, with planner free to choose. The candidate index is rolled back; no permanent schema changes or API grants. Actual performance pending local execution. Rehearsal holds writer-excluding locks and should run only with catalogue writers idle.

## P2.5e.4b — Permanent category filter index

Developer-supplied P2.5e.4a log confirms first and next page result equivalence, 792 kB candidate index, and successful rollback. Optimized first page measured 4.133, 4.405, 4.089 ms (median 4.133 ms); next page 2.022, 1.997, 2.038 ms (median 2.022 ms). The earlier E4 median was 581.016 ms (approximately 140.6x cross-benchmark ratio; full same-session baseline unavailable). These are local SQL timings, not API or phone timings. The observed merge join uses the partial product index. Retain the exact rehearsed index, repeat both page-equivalence and timing checks under locks, verify index validity and readiness and unchanged API permissions before commit. No changes to catalogue records or enrichment contents. Permanent installation and post-install benchmark results pending developer execution. Complete E4 storage and other query-shape measurements are still needed.

## P2.5e.4 final benchmarks and P2.5e.5a restricted detail read rehearsal

Developer-supplied complete post-commit benchmark: all six table counts and denied API access verified, all indexes valid/ready. Three measured SQL executions after one warmup, median/max milliseconds: detail 0.011/0.017; product categories 0.010/0.011; shortcuts 0.015/0.019; first page 0.026/0.026; keyset 0.025/0.027; category+name 9.502/9.560; category+India+NOVA 4.296/4.608. Earlier combined median 581.016 ms; cross-benchmark ratio 135.25x (not controlled paired comparison). All seven sampled query shapes below 300 ms; not API/network or load benchmarks. Relation storage including indexes: catalogue 7,917,248,512 bytes; catalogue_ext 8,796,143,616 bytes; combined 16,713,392,128 bytes. Excludes WAL and other schemas. No benchmark writes.

P2.5e.5a: transaction-only security-barrier view rehearsal with SELECT-only serving-role grant, no direct enrichment table access, live ID/GTIN/source-code and duplicate/obsolete guards, checked USDA link gating, nullable metadata and image-candidate flag (not a download). No persistent grants, no endpoint or network requests. Full fingerprints were verified at E3b; base content changes require revalidation, view does not recalculate full fingerprints. SQL execution pending developer verification. Run with catalogue writers idle.

### P2.5e.5a.1 - Bounded fixture discovery correction

Developer execution reached temporary view creation and SELECT grant, but the original unbounded nullable-USDA fixture selection timed out at 60 seconds. The corrected rehearsal chooses at most 256 primary-key candidates from each of usda_metadata and product_metadata, then checks the actual view by individual record_id; it fails if no appropriate fixture is found. Retains the original security-barrier view definition, timeout, base-table locks, positive/nullable/absent-ID role tests, six direct-read denials, permission checks and rollback. No permanent grants or schema changes in this increment. The view and grants from the failed run should be absent after the psql transaction closed; verify before retry. Corrected SQL execution and point-lookup performance pending developer verification.

### P2.5e.5b - Permanent restricted product detail view

Developer log confirms the corrected P2.5e.5a rehearsal passed bounded indexed fixture discovery, SELECT-only privilege checks, actual food_api reads with checked USDA/image and nullable USDA fixtures, absent-ID handling, all six direct-read denials, and rollback of temporary view and grants. The permanent migration reuses the exact tested view, locks, guards and role tests, then commits only after those tests succeed. Post-commit verification checks view existence, schema USAGE without CREATE, SELECT-only view access and continued denial of direct enrichment table and column privileges. The migration refuses a preexisting view; inspect state if a failure occurs after COMMIT. No changes to original serving rows, FastAPI, Android, image retrieval or analytics. The view checks current record ID, GTIN, source code, obsolete and conflict status and checked USDA linkage; it does not recompute the full serving fingerprint. Keep the catalogue snapshot unchanged or revalidate it before exposing metadata after future updates. Permanent migration execution pending developer verification.

### P2.5e.5c - Opt-in extended product detail API

Developer log confirms permanent restricted view migration COMMIT and post-commit privilege verification. Add GET `/products/{barcode}/extended`, default disabled unless FOOD_EXTENDED_DETAILS_ENABLED=1. Existing routes remain untouched. Reuse baseline barcode normalization, resolve up to two base rows using the indexed normalized GTIN, reject conflict/duplicate/obsolete records, then query the restricted view by record ID and GTIN. Both reads share a read-only repeatable-read transaction, bounded pool acquisition and 2.5s per-statement timeout. The response contains schema version 1, source metadata projection, nullable checked USDA category fields and image candidate availability only. No external image request, URL, research event, new database privileges, or model invocation. Missing metadata is distinct from missing base product; no claim of current source completeness or health rating. Full SQL content read-back digest remains outstanding; do not change base snapshot without revalidation. Synthetic HTTP tests supplied; live endpoint, API regression and latency tests pending. Feature remains disabled by default.

## P2.5e.5d / P2.5e.6a - Verified extended details and category access rehearsal

Live extended details validation (user-reported): 13/13 unit tests in 0.029 s; checked USDA/image fixture local HTTP min/median/max 2.57/2.84/3.55 ms, nullable USDA 2.36/2.48/3.00 ms (five measured requests per fixture). Both exact JSON projections and legacy identities matched; invalid, missing and ambiguous barcodes and legacy conflict/search smoke passed. No DB writes or external image requests. Bounded sample only, not full SQL read-back digest or complete regression.

P2.5e.6a introduces a rollback-only rehearsal of three owner-mediated category read views: dictionary, browse shortcuts, and membership with staged identity. The views expose only category data and identity keys; they intentionally allow planner predicate pushdown (no row-security boundary). The actual browse query joins current catalogue identity, excludes obsolete records and reports existing barcode conflict flags; snapshot category counts are not live filtered counts. Tests compare four bounded query shapes under food_api with direct admin projections, test the eight shortcuts and absent category, check no direct table grants, and roll back all new access. Local SQL results pending. No endpoint or image/telemetry change. Full SQL content digest audit remains outstanding.

## P2.5e.6a results / P2.5e.6b - Permanent category read access

Rehearsal log verified: all four exact page projections matched (21 rows each), eight shortcuts and dictionary readable under food_api, six direct reads denied, and rollback preserved existing details access. Three measured SQL executions after one warm-up per query: first page 23.284/37.415/33.565 ms; next page 24.247/26.943/25.767 ms; name filter 29.064/26.942/25.617 ms; India+NOVA 4.408/4.338/4.383 ms. All below the 300 ms target for these fixtures; not HTTP or device latency.

P2.5e.6b preserves the tested view definitions, permissions and four exact-result comparisons. It omits the repeated timing runs, commits only after the checks pass and then verifies persisted privileges. No direct base enrichment table grants, new endpoints, images or telemetry. Permanent execution pending; if post-commit verification fails, inspect existing views rather than rerun. Full SQL content read-back digest remains outstanding.

## P2.5e.6b results / P2.5e.6c - Category browse HTTP endpoints

Permanent category views committed; all four 21-row projections matched, eight shortcuts and dictionary reads passed, all six direct enrichment reads denied; post-commit checks passed. No changes to legacy API behavior.

Add opt-in FOOD_CATEGORY_BROWSE_ENABLED=1, GET /browse/categories and GET /browse/products (namespace, category_hash, optional q/scope/nova/india_only/after_id/limit). Three allowed namespaces, lowercase 64-character SHA-256 category key, literal escaped ILIKE, parameterized filters, active rows and existing identity joins, record_id keyset pagination, limit+1 (default 20, maximum 50). Snapshot counts are not live filtered counts. Transactions read-only repeatable read with 2500 ms per-statement timeout; no access logging additions, image requests or telemetry. Synthetic HTTP tests and live verification pending. Full SQL content read-back digest remains outstanding.

## P2.5e.6c/d results / P2.5e.7a - Image candidate access rehearsal

13/13 category HTTP unit tests passed. Bounded live verification: exact JSON for all eight shapes; shortcut 2.66 ms, first 26.90 ms, next 23.48 ms, name 27.17 ms, brand 24.26 ms, all 28.29 ms, India/NOVA 6.23 ms, empty 2.75 ms median. All eight medians below 300 ms; seven invalid/unknown contracts, read-only privilege checks and legacy search/detail smoke passed. Not a full SQL digest audit or mobile latency measurement.

Rehearse owner-mediated security-barrier image_candidate_read view, with exact record ID, GTIN and source-code joins, active singleton checks, strict 13-digit source code and GTIN correspondence. Only the internal reference, fingerprint and dimensions are exposed to the backend role, never the client. Bounded positive and missing-candidate fixture selection; compare complete reference with direct-table projection. Verify six direct table read denials, no write grants, existing view access and rollback. No network, image downloads, telemetry or permanent grants. Live SQL verification pending. Image delivery remains disabled; source licensing/attribution and transport review required before enabling it. Base snapshot changes require fingerprint revalidation; full SQL content read-back audit remains outstanding.

## P2.5e.7a result / P2.5e.7b - Permanent restricted image candidate access

Developer-supplied local rehearsal log confirms bounded positive/negative fixtures, exact candidate projection, missing image and absent ID checks, six direct-read denials under food_api, and rollback preserving prior grants. No external image requests.

Permanent migration retains the exact rehearsed view definition, fixture checks, role checks and existing guards. Commit only after checks pass; then verify SELECT-only access to the image view, security-barrier option, existing view grants and no direct table or column privileges. Does not fetch images or change API code. Permanent execution pending. Live transport, image license/attribution review and full SQL content read-back digest remain outstanding. Revalidate fingerprints after base catalogue changes.

## P2.5e.7c — Opt-in product image endpoint (live verification pending)

P2.5e.7b live migration passed: exact candidate projection, missing/absent records, six direct-read denials, COMMIT, and post-commit security-barrier/SELECT-only verification. No image requests were made.

Adds GET /products/{barcode}/image using existing normalized GTIN lookup, bounded image-candidate view, source URL reconstruction and process-local P2.5d.3 cache. Read-only repeatable-read transaction with 2500 ms statement timeout; releases connection before transport. Both FOOD_PRODUCT_IMAGES_ENABLED and FOOD_PRODUCT_IMAGE_UPSTREAM_ENABLED default off. Local-only development; run one worker, loopback, no proxy/tunnel or access logs. The upstream flag is not approved for use yet. No client-provided URLs, redirects, proxies, retry, disk caching or research telemetry. Cache bounds unchanged. Image responses include source credit and terms link; final per-image licensing/attribution and UI presentation require review. Official API docs: https://openfoodfacts.github.io/openfoodfacts-server/api/ and https://openfoodfacts.github.io/openfoodfacts-server/api/tutorials/license-be-on-the-legal-side/ . Terms page unavailable to crawler during review. Full SQL read-back digest remains outstanding. No database migration required.

## P2.5e.7d result / P2.5f.1 — Android extended metadata panel (device verification pending)

Developer-supplied local logs: image endpoint 13/13, cache 12/12; real candidate and disabled-upstream checks passed. Isolated live fixture retrieved one validated JPEG (152 x 400, 14,785 bytes); first request 1692.46 ms, repeat 7.94 ms, identical bytes and exactly one actual upstream attempt, no retained image files. This is a single-fixture local result, not a general performance claim. Upstream disabled again. Private academic demo only; public-release license/redistribution review deferred, basic source attribution retained, existing image endpoint remains local-test-only. No change to the image transport or network exposure.

Adds explicit More product information panel to identity-verified ExplorerDetailFragment; read-only private HTTPS /products/{barcode}/extended client, exact v1 projection and record ID/GTIN verification, nullable source fields, bounded tag and packaging rendering, source attribution and image-reference availability only. No automatic requests, telemetry, image requests, disk caching, save-schema changes or health recommendations. Failure is isolated to optional panel; existing details and save/review actions remain unchanged. Request cancelled on reload, view destruction or origin change. Six JVM model tests; Android build and on-device parsing/lifecycle/transport verification pending. Category browsing UI, photograph delivery on device, saved metadata and full database content read-back digest remain outstanding. No database migration required.

## P2.5f.1a — Android extended metadata presentation refinement (device verification pending)

Developer logs: P2.5f.1 Gradle unit tests, assembleDebug and emulator install succeeded; private HTTPS phone demo healthy with research analytics disabled. Developer screenshot confirms live metadata retrieval; device checklist marked all ten checks. Overview presentation showed raw taxonomy tags and repetitive missing fields.

Changes: display-only compact overview with bold field headings, readable English taxonomy slugs (unknown languages preserved), bounded values and a collapsed All source fields section retaining the original decoded display rows including missing/empty distinctions and technical fields. Source attribution and missing-field caveat retained. No API, database, network, image-fetch, saved-data or inference changes. Android compilation and device verification of the refinement pending.

## P2.5f.1a — Developer-local build and visual verification (2026-12-12)

Developer logs confirmed the exact installer dry run and installation, clean
Git whitespace check, and successful testDebugUnitTest / assembleDebug /
installDebug on Pixel_8_Pro(AVD) with JDK 25. Screenshot of Skimmed Milk
shows the refined headings, readable category and food-group slugs, image
availability without download, source caveat and collapsed All source fields.
The developer accepted the appearance. This does not independently verify
all expanded fields or every functional device path. No database changes.

## P2.5f.2 — Android category browsing network foundation (candidate)

Baseline HEAD 912ff5e3eeba7ed8a66bfc31bf106f4b4f767bd5 on
feature/phase2-extended-product-info; earlier uncommitted Phase 2 work retained.
Developer live responses verified eight ordered OFF food-group shortcuts and
the Milk and dairy first page (record IDs 27 and 43, has_more true, cursor 43;
nullable recorded NOVA preserved). Counts are snapshot_before_live_filters,
not live filtered totals. The new ExplorerBrowseModel, ExplorerBrowseApi and
ExplorerBrowseModelTest reuse existing ExplorerItem, ExplorerScope, query
validation and private HTTPS origin validation. Category text is optional;
exact namespace, digest, source value and snapshot count are checked on pages.
Keyset cursor, positive increasing IDs, page size and NOVA/India filters
are validated; null and barcode conflict metadata are preserved. The browse
backend does not truncate source names; client summaries visibly shorten
fields above 300 Unicode code points for compatibility with ExplorerItem.
Category values are bounded at 16,384 UTF-16 units and shortcut names at 300.
Separate view-local state rejects obsolete tickets and overlapping next-page
requests, retains previous pages on failed continuation, and caps loaded rows
at 500. UI must reset state and cancel requests when the selected origin or
view changes. HTTPS uses default TLS validation, no proxy/redirects, GET,
5s connect and 8s read socket timeouts (not a total request deadline),
512 KiB success and 8 KiB typed error body limits, no pilot headers, persistent
cache, automatic retries, images or telemetry. Disabled, category missing,
server timeout, database, connection and invalid/unexpected cases are distinct.
Nine Kotlin model/state/error-mapping methods passed in a JVM assertion
harness; networking compiled against org.json stubs, not actual Android JSON.
Actual Android Gradle build, decoder and private HTTPS device verification
remain pending. No UI wiring, backend, database, image or saved-data changes.
Full SQL content read-back digest and actual mobile telemetry remain outstanding;
keep research collection disabled.

## P2.5f.2 — Developer-local build verification (2026-12-12)
Developer terminal output confirmed installer dry run, all 23 source hash guards,
installation and clean git diff --check, targeted ExplorerBrowseModelTest,
full testDebugUnitTest / assembleDebug and Pixel_8_Pro emulator installation
(BUILD SUCCESSFUL). Live Android JSON decoding and HTTPS retrieval not yet tested.

## P2.5f.3 — Food Explorer category integration (candidate)
Reuses existing Explorer list, filters, detail identity checks and independent
search/browse states. A compact explicit category chooser loads the eight server
shortcuts on demand; no hardcoded category identity or displayed snapshot counts.
Selection submits the current optional search and filters; blank text is valid
only in category mode. Clear returns to ordinary search without submitting.
Changed inputs invalidate loaded pages; failed continuation retains prior rows
and cursor. Same-origin detail Back preserves submitted category, filters and list
position in fragment memory; origin change or unrelated teardown clears state.
No persistence, analytics headers, image requests, new dependencies or backend
changes. Candidate UI/installer static checks only; actual Android compilation,
JSON decoding, private HTTPS, pagination, device lifecycle and light/dark rendering
remain pending. Keep real research telemetry disabled and image upstream off.

## P2.5f.4 — Consolidated category browsing verification (2026-12-12)

Developer terminal evidence: P2.5f.3 dry-run and installation passed all 203
upstream hash, branch, baseline, resource and target guards; git diff --check
reported no errors. Full :app:testDebugUnitTest, :app:assembleDebug and
:app:installDebug command succeeded in 5 seconds (48 actionable tasks:
21 executed, 27 up-to-date), including Pixel_8_Pro emulator installation.
Developer reported 15/15 device checks passed: ordinary search, category picker,
all eight shortcuts, blank-query category browse, pagination, within-category
search, recorded NOVA and India-tagged filters, switching categories, product
details, Back restoration, Clear, light/dark themes and analytics disabled.
Three screenshots corroborate the light-theme initial screen, eight-option
picker, and Milk and dairy page with 20 loaded records, separate scrollbar,
nullable NOVA display and Load more. First two products match the previously
supplied live API response. Live Android JSON/HTTPS retrieval is therefore
verified within the developer-reported functional scope.

P2.5e.6c/d backend evidence remains 13/13 unit tests and eight verified local
HTTP shapes (median 2.66–28.29 ms, not phone or load-test latency). No new
backend benchmark or database operation was conducted in this closeout.
Offline/timeout behavior and live origin-change handling were not explicitly
verified on device in this checklist. Full SQL enrichment content read-back
digest remains outstanding. Category counts overlap and snapshot counts are
not live filtered totals. No new telemetry or image requests are introduced.
Real analytics remains disabled per developer checklist. Product photograph
serving stays disabled outside the existing isolated local test scope; next
proposed increment P2.5g.1 audits transport, attribution/licensing, destination
controls and launcher configuration before any Android image delivery.


## P2.5g.1 — Product photograph infrastructure audit (2026-12-12)

P2.5f.4 report-only installation and git diff --check passed in developer
terminal output. Audited the ten supplied current files, including the image
API, cache, URL/probe modules, restricted SQL view, tests, API registration
and phone_demo launcher. No live image fetch or database operation performed.

Existing image path: GET /products/{barcode}/image, normalized GTIN, active
singleton base record and restricted security-barrier candidate view, exact
source code/key/revision URL reconstruction on images.openfoodfacts.org.
The view checks current record identity, obsolete status and conflict keys,
but does not recompute full serving fingerprints. PostgreSQL transaction is
read-only and released before network access. Both feature flags must be 1
for an upstream fetch. JPEG format, exact staged dimensions (1..400 pixels)
and a 2 MiB body cap are checked. No redirect, proxy, automatic retry or disk
cache. Cache: 64 entries, 16 MiB compressed payload, one fetch per process,
two seconds spacing after completion, 3600s positive/60s negative TTL and
300s cooldown. These are per-process bounds, not distributed rate limits.
The 10s socket timeout is not a total download deadline. Cache key binds
identity, fingerprint, URL, revision and dimensions but omits image_id;
include it in the next implementation. Existing generic error mappings do not
distinguish every upstream failure or honor an upstream Retry-After duration.

Deployment blocker: phone_demo.demo_env() inherits both image flags from the
parent environment; it forces real analytics off and removes the pilot token
but does not explicitly force image flags off. It exposes a private foreground
HTTPS root proxy to loopback Uvicorn. product_image checks request.client.host
for loopback; this is not an independent authorization boundary behind a
reverse proxy, and forwarded-header behavior has not been verified here.
Do not enable either image flag for phone serving yet. Next step must make
normal launcher fail closed for images, define explicitly opted-in restricted
private delivery, verify access policy and proxy behavior with negative tests,
and enforce single-worker bounds. No Funnel/public access or pilot analytics.
Use explicit user-triggered detail photo loading first, not list prefetch,
and retain a placeholder on failure. No direct Android-to-OFF requests.
Do not forward user/device identifiers, credentials or analytics headers to OFF;
ordinary upstream network metadata and requested product image path remain
visible to the source. No new logging of product activity.

Licensing review: official OFF documentation links product images to CC BY-SA
3.0 and distinguishes the ODbL database and Database Contents License. Preserve
appropriate creator/source credit when supplied, link to original and license,
identify modifications when applicable and respect ShareAlike for adaptations.
Existing response provides generic OFF contributor attribution and terms/source
links, not verified per-image credit or direct license link. Package graphics
may carry additional rights. Direct terms page returned crawler block; full
terms and attribution guidance and per-image credit availability must be
reviewed before delivery, and public redistribution is not approved here.
Database licensing/reuse also remains a separate release issue.
Sources:
https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/
https://creativecommons.org/licenses/by-sa/3.0/
https://world.openfoodfacts.org/terms-of-use
https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/
https://tailscale.com/docs/features/tailscale-serve
https://uvicorn.dev/deployment/

Authoring-environment verification: exact uploaded D2 offline self-test
(including D1 URL fixtures) and 12/12 cache unit tests passed. No live endpoint
or proxy test, no full SQL digest, no permission changes and no new Android
code. Previous 13/13 endpoint tests and one live JPEG/cache result remain
historical developer evidence, not newly reproduced. Next P2.5g.2 is controlled
private image delivery hardening, subject to access and attribution checks.
Real research analytics and image upstream delivery remain disabled.


## P2.5g.2a — Fail-closed image access and cache identity (candidate)

Developer supplied successful P2.5g.1 report installer dry-run and apply;
git diff --check clean. Normal phone_demo explicitly forces both image flags
off, removes the independent local-image-test token, retains real analytics
off and explicitly selects one Uvicorn worker. Image endpoint now requires
loopback plus one matching 64-character lowercase hex local-test token in
X-IngrediScope-Local-Image-Token. Reject duplicate or missing
credentials, invalid configuration and forwarding headers before database or
cache access. This is a local-test gate, not authorization for proxied phone
requests; never proxy the test listener, never embed the token in Android.
Cache validates and includes positive integer image_id in its identity, in
addition to prior source fields. No TTL, transport, DB, UI, or telemetry
changes. Previously unauthenticated local image-test requests now return
403 when the image route is enabled. No live upstream access in this step.
Socket deadline, Retry-After, private HTTPS access policy, source credit and
licensing remain outstanding. Actual image delivery remains off.
Authoring tests: seven pure access-policy tests, 14 cache tests, launcher
self-test and D2 URL/JPEG offline self-test passed. Endpoint test source
updated for the new local gate; actual endpoint suite requires the complete
project and integration environment and has not run here. No live server,
database or image calls. Target-machine tests and launcher restart verification
pending. Do not start an image-enabled server or upload credentials.

## P2.5g.2a — Developer-local verification

Developer terminal log: exact branch/baseline, ten source hashes and eight
installer target guards passed; git diff --check clean. All 36 tests passed
(7 local access, 14 cache, 15 endpoint) in 0.066 s. D2 offline URL/JPEG and
rate-limit fixtures passed. Phone launcher mock self-test passed including
forced-off image/analytics flags, proxy rejection and mock child shutdown.
This verifies configuration and mocked requests, not a live restart, proxy
boundary or external image retrieval. Images and real telemetry remain off.

## P2.5g.2b — Isolated image transport and cooldown (candidate)

Use one short-lived subprocess per admitted cache miss, with a 15-second
subprocess.run timeout and existing 10-second socket timeout. Timeout kills
and reaps the worker before cache admission is released; no automatic retry,
redirect, proxy, cookies, inherited pilot credential or persistent image file.
The worker receives only allowlisted verified catalogue image fields over
stdin, validates the exact OFF URL, bounded 2 MiB JPEG, source dimensions
and response headers, then returns a bounded trusted internal JSON message
with optional base64 bytes. Parent revalidates result and JPEG. The output
length is checked after capture; the trusted worker emits bounded data, not
raw upstream output. This is a worker-lifetime timeout, not a strict total
HTTP deadline: process creation, teardown, parent decoding, DB and queueing
are outside it. Subprocess creation overhead and macOS TLS trust must be
verified on target. Worker environment deliberately excludes parent proxy,
credential and custom certificate variables; default TLS verification remains.
Cache cooldown is at least 300 seconds, or longer for valid Retry-After
seconds/HTTP-date on blocked or other upstream-error responses. Malformed
values fall back to base cooldown; very large delay-seconds block further
misses for the process; duplicate valid values use the longest. No durable
cooldown across process restart. Existing cache hits remain available during
cooldown. Timeout/worker failure map to temporary unavailability and cooldown.
No new API authorization, grants, Android source, upstream requests, research
telemetry or image storage. Normal phone launcher stays disabled. 12 new
transport tests plus 21 access/cache tests passed in authoring environment,
including an actual sleeping subprocess timeout and invalid-input worker
execution; existing endpoint test source extended for two transport outcomes.
Target 48-test regression and live transport, licence/attribution and private
HTTPS boundary verification remain pending. No live retrieval authorized.

## P2.5g.2b — Target-machine verification
Developer terminal evidence: exact installer guards passed, six files installed,
Git diff --check clean. All 48 tests passed in 0.325 s (12 transport, seven
access, 14 cache, 15 endpoint). Actual subprocess timeout, invalid worker
input, Retry-After and cooldown checks passed. URL/JPEG and isolated launcher
self-tests passed. These are offline checks, not live TLS/upstream verification.
No real image delivery or telemetry enabled.

## P2.5g.2c.1 — Restricted HTTPS synthetic image rehearsal (candidate)
Add a separate default-disabled /images/development-fixture route and one-shot
phone_demo start-image-fixture command. Original generated 240x160 JPEG only;
no catalogue identity, OFF requests, image cache, user data or database writes
in this route. Normal launcher strips inherited fixture settings and credentials.
Explicit mode uses a random 256-bit process-session token, exact tailnet Host,
raw loopback peer with Uvicorn proxy-header processing disabled, one worker,
no access logs, certificate-verified HTTPS and existing foreground private Serve
configuration guards. The token is not printed, persisted or passed to Android.
Missing/wrong tokens must fail; authorized fixture bytes/digest/dimensions and
no-store headers must match, real product-image route must still return disabled.
Existing health/model/fixture Insights checks run first. The one-shot session
then shuts down its owned services; normal launcher remains unchanged in behavior.
The host check and token are not user authentication or proof of tailnet ACLs;
review configured access with the administrator before running, never enable
Funnel or public exposure. Local HTTP with a spoofed Host and valid token could
pass the application gate; trust is limited to the supervised local environment.
The probe runs on the Mac through private HTTPS, not an Android device. No
real product images, Android code, new grants, upstream TLS verification,
per-image attribution or licence compliance established. OFF official licensing
reference: https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/ .
Tailscale Serve reference: https://tailscale.com/docs/features/tailscale-serve .
12 new offline tests and existing 33 locally runnable access/cache/transport
tests passed; full endpoint tests require target integration environment.
Live proxy header behavior, TLS and shutdown remain pending. Real image flags
and research telemetry must remain off. No dependencies or migrations added.

## P2.5g.2c.1 — Target-machine verification
Developer terminal logs: all 60 tests passed in 0.348 s, launcher self-test
passed. First rehearsal stopped because Mac Tailscale was disconnected;
after connection, PostgreSQL readiness, MPS model load, catalogue, inference,
fixture Insights and private HTTPS synthetic JPEG passed. Missing/wrong
credentials denied, real image route disabled, owned Serve and FastAPI
shut down gracefully; pre-existing PostgreSQL preserved. Mac probe only,
not Android. No actual OFF photo or upstream TLS verification.

## P2.5g.2c.2a — Image attribution evidence audit (candidate)
Current candidate view has raw image ID, selected key, revision and dimensions
but no uploader/creator credit. Add read-only one-product audit using existing
restricted resolver; optionally compare locally saved OFF API v2 metadata
against the exact live candidate, reject missing/stale source identity, credit,
revision or dimensions. Credit presence is reported without recording the
contributor identifier. No HTTP fetch by script, no image bytes, no new grants,
no database writes or Android changes. Nine offline parser tests passed.
Metadata match does not prove authorship or licensing compliance. Review
source-supplied credit, rights notices and licence terms before delivery.
Legacy flat image schema only; reject unsupported schemas rather than infer.
OFF docs: https://openfoodfacts.github.io/openfoodfacts-server/api/how-to-download-images/
https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/
https://creativecommons.org/licenses/by-sa/3.0/
Full OFF terms and wiki attribution guidance not accessible during review.
Target read-only candidate lookup and source metadata review pending. Both
real image flags remain disabled, no public deployment authorization.

## P2.5g.2c.2a — Target verification
Developer logs: installer guards and Git diff --check passed; 9/9 parser tests
passed. Restricted live PostgreSQL lookup returned record 27, GTIN14
05607047021262, front_pt, image ID 7, revision 29, 152x400. One OFF API v2
metadata request matched all candidate fields and supplied uploader credit.
No contributor identifier retained in the shared report. The temporary metadata
file was scheduled for deletion by the shell trap. Legal approval remains false.

## P2.5g.2c.2b — One-product local photograph review (candidate)
Add standalone local review CLI, fixed to the above candidate. Repeat legacy
metadata validation before fetch; use existing isolated 15-second bounded
transport for exactly one image attempt, no automatic retries. Validate JPEG
again in parent and recheck full catalogue identity/fingerprint after fetch.
Return byte count, SHA256, status and retry instruction without uploader credit
in stdout. A private temporary local HTML file contains original JPEG bytes,
HTML-escaped source uploader credit, source product/image links, CC BY-SA 3.0
link and derivative notice. No remote automatic page resources. User opens
and deletes temporary review directory after inspection; browser may retain
local history/cache, and abrupt interruption may leave temporary files.
No image HTTP routes, launcher flags, Android, database writes or persistent
catalogue storage added. No legal approval: uploader field is not independent
proof of authorship; packaging rights and OFF terms/attribution guidance need
review. Review OFF terms before actual fetch, and use only the one-shot local
command. No real image feature flags or telemetry enabled. Repeated CLI runs
are not covered by process-local rate control; do not loop or retry on failure.
10 new review tests and 42 existing attribution, transport, access and cache
unit tests passed offline in author environment. Target combined 79-test suite
and actual macOS image download/TLS remain unverified. Private HTTPS real
photograph delivery and Android integration remain subsequent increments.


### P2.5g.2c.2c — one reviewed real photograph over private HTTPS

- Developer confirmed P2.5g.2c.2b installer, 79/79 regression tests, one live JPEG request, 14,785 bytes, 152 × 400, SHA-256 `3940f110739738d8b419c48457f56b118acc9c9c3639ee71895efe6ed73b82c0`. Screenshot displayed intended product and attribution. No legal approval claimed.
- Candidate only: GTIN 05607047021262, record 27, front_pt revision 29, image ID 7.
- Candidate implementation: explicit one-shot launcher with source notice review acknowledgement and local metadata; revalidate identity and credit, one bounded upstream fetch, exact reviewed digest, no automatic retry. JSON envelope keeps JPEG and attribution together; separate credential/host-gated route. Normal launcher clears reviewed bundle and flag; general product image, synthetic fixture and research analytics remain disabled during reviewed mode.
- Bundle held in child process environment for short rehearsal, not written to repository; same-user process inspection remains possible. No contributor identity in logs. Mac-to-Mac rehearsal, not Android or production auth. Snapshot rechecked after fetch, not continuously refreshed. Review source terms/rights before sharing. Target tests and live HTTPS pending.


### P2.5g.3 — Android reviewed-image network foundation

- Developer verified P2.5g.2c.2c: 89/89 regression tests, actual single upstream JPEG and attribution matching reviewed digest, private HTTPS authorized delivery and credential denials, disabled general image route, fixture Insights and model readiness, graceful owned service shutdown with existing PostgreSQL preserved. Mac client only.
- Candidate Android implementation: explicit debug-only selected private HTTPS origin, exact reviewed product identity, in-memory session credential, bounded 32 KiB JSON response, strict expected fields, canonical Base64, 14,785-byte exact reviewed SHA-256, JPEG bounds/full decode and source credit/links/notice validation. No legal approval asserted.
- Single-slot view-scoped retention of validated bytes and credit; no disk cache, no automatic fetch, no general product images, no retries or telemetry. Consumer must clear state and cancel requests when leaving/changing origin, product or session. Seven pure Kotlin test methods passed in a JVM assertion harness; actual Gradle compilation, Android JSON and bitmap decoding, positive real bundle test and device HTTPS remain pending.
- No UI or credential provisioning implemented. Existing one-shot launcher exits after its own probe; separate restricted Android rehearsal session required before device use. Do not embed credentials, enable general image delivery or broaden photo access. Socket read timeout is not an overall deadline. Android JSON parser does not independently reject duplicate object keys. No database, backend, Spark or model changes.

## P2.5g.3 - Target Android build verification
Developer logs: installer guards and git diff --check passed; targeted
ExplorerImageModelTest task succeeded in 3 s; full testDebugUnitTest,
assembleDebug and installDebug succeeded in 2 s, emulator installed.
Android live JSON, JPEG decoding and HTTPS retrieval still pending.

## P2.5g.3a - Restricted Android rehearsal session (candidate)
Add explicit start-android-reviewed-image command, reusing the reviewed
single-image bundle and existing private HTTPS probes. Developer enters a
fresh randomly generated 64-character hex credential at a masked TTY prompt.
No credential argument, file, terminal output or committed secret. Ten-minute
monotonic deadline starts immediately before API startup and is checked on
the reviewed route before and after bundle validation. Supervised loop
checks child processes, host and private Serve configuration; stop/expiry
ends owned services. Normal launcher clears deadline; original one-shot
behavior unchanged. General image routes and research analytics remain off.
Deadline restricts new responses, not previously delivered bytes or a response
already in flight. Existing environment bundle/credential remain visible to
same-user process inspection. Tailnet ACL remains external; no public release.
Mac Python monotonic cross-process behavior, actual private session and Android
UI/credential provisioning remain target checks. No additional OFF request
needed until the Android UI is installed.

## P2.5g.3a — Target offline verification
Developer confirmed installer and Git guards, 98/98 backend tests in 0.381 s, and phone launcher self-test. Live ten-minute session still pending.

## P2.5g.4 — Reviewed photograph UI (candidate)
Debug-only, exact reviewed record 27 / GTIN 05607047021262. Explicit masked credential dialog, secure dialog window, no saved input state or app persistence; keyboard/device trust and memory lifetime limitations remain. No credential logs or auto-fetch. Existing detail actions and metadata preserved. Single image displayed with complete credit and selectable source/licence references, no external navigation or editing; cleared on hide, reload, stop, origin invalidation and destroy. In-flight cancellation suppresses stale results; blocking network calls may finish later. General image delivery and research analytics remain disabled. Android SDK compilation, live session and device verification pending.

## P2.5g.4 — Developer visual verification
- Developer confirmed successful Android reviewed photograph rendering for record 27 / GTIN 05607047021262. Screenshot shows the matching product, preserved proportions, source uploader credit, selected photograph and product URLs, CC BY-SA 3.0 and modification notice. Earlier screenshot showed the unavailable-session state correctly. Earlier category-disabled state was traced to the missing feature flag; manual export before restarting was recommended. A separate category retest response was not supplied. Earlier Android rehearsal lost Tailscale connectivity and cleaned up owned services; subsequent success confirms one live Android image path, not all lifecycle cases. P2.5g.4 installer/build logs, full device checklist, live expiry and credential-denial/hide/navigation checks remain outstanding. No general image or public release approval.

## P2.5g.4a — Launcher catalogue readiness (candidate)
- Explicitly enable FOOD_CATEGORY_BROWSE_ENABLED and FOOD_EXTENDED_DETAILS_ENABLED in every supervised demo child environment. Keep general image flags and real research analytics off, existing reviewed-photo session behavior unchanged.
- Verify eight ordered distinct category shortcuts, schema and snapshot count basis, plus known record 27 extended metadata fixture, locally and through private HTTPS before announcing readiness. Include both checks in launcher status. No additional upstream image request, database modification, Android or Spark change. Readiness is a fixed development-snapshot smoke check, not full catalogue coverage or latency verification.
- Five offline tests for feature flags, valid/invalid readiness payloads, identity and duplicate rejection. Actual Mac launcher regression and live readiness remain pending.

## P2.5g.4a - Developer verification
- Installer and five readiness tests passed, plus launcher self-test. Live local and private HTTPS category and extended-details checks passed; research analytics disabled. The category flag had been exported in the parent shell, so a clean-shell live startup was not independently demonstrated. No credentials retained in this report.

## P2.5g.5a.1 - Generalized local photograph eligibility (candidate)
- Add an explicit supported-GTIN read-only eligibility and optional one-image local review path. Validate exact catalogue projection, selected image ID/revision/dimensions/URL and source-supplied uploader credit. Recheck identity before and after the bounded download. No serving, automatic downloads, new persistence, database writes or changes to normal launcher. Metadata must be provided by operator; eligibility is technical only, not legal approval. Current OFF 13-digit source-code scope and legacy API v2 metadata constraints remain.
- Eleven offline tests cover two synthetic candidate identities, invalid and stale inputs, single request and no retry, HTML attribution, directory checks. Target tests and second live product review pending. No production authentication, general image delivery or thumbnails enabled.

## P2.5g.5a.2 — Two-product key-free private demonstration (candidate)

P2.5g.5a.1 verified on developer Mac: 35 tests passed; second live candidate record 43, GTIN 05000169015285, front_en, ID 1, revision 3, 300x400, 23854 bytes, SHA-256 986f76ec98df51ec004ca0405a4264a6a807f5d43bf645f3cf71d8c57038bfec; local screenshot confirms product and attribution. Earlier record 27 displayed on Android.

New explicit `start-catalogue-images` mode preloads only the two reviewed photographs, revalidating candidate, source attribution and digest. At most two metadata requests and two image requests per successful startup, sequentially spaced, no retries. A 30-minute monotonic deadline and supervised private Serve lifecycle apply. General image routes, fixture image routes and research analytics stay disabled. Normal `start` strips inherited demo image variables. No manual application key: access relies on the existing private tailnet permissions and trusted local machine, not end-user authentication; host/peer checks alone are not authentication. No public Funnel or untrusted tailnet devices. Bundle data retained only in child environment, subject to same-user inspection. No HTTP upstream fetch, no disk image cache. Android debug-only client validates fixed reviewed product identity, digest, dimensions and attribution; explicit load, compact linked credits, stale response protection, cleanup. Old one-shot backend routes remain available independently; new UI uses only the new demo route. This is not general catalogue image eligibility or production release. OFF CC BY-SA attribution retained; no legal certification. Live startup, Android compilation/device testing and full backend regression pending.


## P2.5g.5a.2 verification and P2.5g.5b candidate
Developer reported 23/23 backend tests, Android Gradle test/build/install success, live diagnostic two-image preparation and private HTTPS success, and six of six Android device checks. Original startup ValueError did not recur; cause unconfirmed. No independent device screenshots supplied for this two-image increment.
P2.5g.5b adds an opt-in 30-minute general catalogue image session, without startup downloads. Read-only identity and supported source URL, live legacy attribution and dimensions, bounded JPEG and digest verification, one in-flight fetch, two-second spacing, 12 attempted upstream product preparations per process, eight cached validated bundles, and conservative stop of new upstream misses after metadata/transport errors. No automatic retry or persistent cache; general mode is disabled in normal launcher. Private tailnet access controls remain the demo boundary, not production authentication. Android uses explicit detail requests, compact source credit and a two-minute (checked on binding), eight-image memory cache for thumbnails on previously viewed products. No upstream calls from list rows. General server and Android regression/device validation pending. Supported candidates only, 256 KiB JPEG cap, possible unavailable images; metadata can be stale or absent. No legal approval asserted; licence and source attribution retained.


### P2.5g.5c — Image-first product detail polish (candidate)

Developer screenshots show four Food Explorer rows with cached photographs and source credit, including two beyond the initial reviewed pair, and a loaded Go Active detail photograph. Developer reported slow first retrieval, faster subsequent retrieval, and manual re-load on reopening. Full P2.5g.5b regression logs are not supplied in this turn.

This Android-only candidate groups the existing product information into themed cards, puts a 216dp image frame above the name and details, retains compact linked attribution, and reuses the existing origin/record/GTIN-bound eight-entry, two-minute memory cache without extending expiry on hits. A cache miss attempts one retrieval when the detail view is resumed; missing or invalid products retain a placeholder; transient failures expose explicit retry. No list prefetch, persistent image storage, changes to server limits, research telemetry, database or DL changes. The existing two-product fallback remains. Navigation/background/origin changes invalidate the active view and stale responses; cancelled requests are joined before another view request. Actual Gradle compilation and on-device visual/lifecycle verification pending.

### P2.5g.5c — Developer build and visual verification

Developer logs confirm 18 source hashes and five target guards, successful dry run and installation, clean git diff --check, and Android testDebugUnitTest, assembleDebug and installDebug success (4 s; 48 actionable tasks, 20 executed). Screenshot shows the image-first Chocolate Duo Ice Cream detail screen with actual photo, linked attribution, overview and ingredients cards. Cached thumbnail behavior had previously been demonstrated with four products. Automatic reload, cache hit behavior after reopening, missing-image and lifecycle cases still require explicit device confirmation. P2.5g.5b complete backend logs have not been supplied.

### P2.5g.6 — Photo credits dialog and final consolidation (candidate)

Replace permanently visible image credit text with a compact, theme-aware Photo credits action under a successfully rendered image. A user-initiated scrollable Material dialog retains the existing exact contributor credit, selected image and source product links, CC BY-SA 3.0 link and modification notice. The link is hidden until a validated image is present. Dismiss and clear dialog/listener with the existing photo reset on pause, reload, origin invalidation and destroy. No changes to image loading, cache policy, backend request limits, database, model, or research analytics. This is a presentation refinement, not removal of attribution. No public release or legal approval asserted.

Final acceptance pending: combined category/extended-detail and image/launcher regression; Android full Gradle unit tests/build; physical device credits links, automatic image display, cache hit, placeholder/failure, filters/pagination/back, metadata, existing save/analysis and disabled research telemetry. Earlier full SQL enrichment readback digest and production access/rate/license review remain outside the verified demonstration scope. Record actual results before closing Phase 2.5 and staging the feature branch; do not commit credentials, local configuration, data dumps, model weights or temporary artifacts. No new Spark run or migration required for this UI refinement.


## P2.5g.6 — Final Phase 2.5 acceptance and checkpoint readiness

### Confirmed developer results
- The photo-credits installer passed its 18 upstream hashes, three target guards, dry run and installation. Initial Kotlin compilation failed at ExplorerDetailFragment.kt line 284 because `com.google.android.material.R.attr.materialButtonTextButtonStyle` was unresolved. The prescribed correction replaces it with `androidx.appcompat.R.attr.borderlessButtonStyle`; the subsequent Android regression, assembly and emulator installation succeeded (4 s, 48 actionable tasks, 11 executed and 37 up-to-date). The final report installer checks the corrected source hash; it does not modify Android code.
- Consolidated backend regression: **156/156 tests passed** in 0.445 s across 15 test modules, covering extended details, category browsing, image access/cache/transport, synthetic and reviewed HTTPS fixtures, attribution, local review, session handling, catalogue readiness, eligibility and general image delivery. Negative-case log messages were expected; this was an offline suite, not a live throughput benchmark.
- Phone launcher self-test passed (catalogue and synthetic Milk inference, isolated environment, private proxy and shutdown fixtures). The later attempt to start a general-image session reported an already-running launcher; this is an existing-session guard, not a failed regression.
- Developer reported **15/15 final device acceptance checks passed**: search; category browsing and filters; pagination; automatic photo loading; fast cached photo reopening; list thumbnails; photo credits dialog open/close; source and licence links; missing-photo placeholders; nutrition and extended details; Back preserves Explorer results; save to library; analyze ingredients; light/dark themes; research analytics disabled.
- The final device checklist is developer-reported. The latest Gradle log explicitly confirms emulator installation; separate physical-phone installation evidence and a final credits-dialog screenshot were not supplied. Prior screenshots demonstrate the photo-first interface and actual product images. No additional screenshot is required to record this reported acceptance.

### Phase 2.5 delivered scope
- Spark OFF/USDA enrichment, snapshot-specific identity mapping, 4,693,004 mapped singleton products, 122,753 category dictionary entries, 13,735,521 category memberships and 3,329,583 image candidates; restricted PostgreSQL views; extended details and category APIs; Android category browsing, filters, pagination and detail integration.
- Opt-in private general-image demo: on-demand validated photographs for supported candidates, automatic loading on opening details, origin/record/GTIN-bound cached thumbnails for previously viewed products, image-first detail cards and compact attribution dialog. No list prefetch; not all image candidates are verified or downloadable. General mode remains subject to its 30-minute session, one in-flight operation, two-second spacing, 12 preparation attempts, eight cached bundles and conservative upstream-failure handling. Android memory cache retains eight images with a two-minute expiry checked on binding.
- Normal launcher enables category/extended-detail features and keeps general images and real research telemetry disabled. Private image delivery uses the restricted tailnet, not production end-user authentication. No public release, production performance claim, full SQL enrichment readback digest, comprehensive image coverage or legal certification asserted. Earlier individual live-session failure causes and some lifecycle cases remain not independently reproduced; automated and developer-reported results are distinguished above.
- No new database migration, Spark job, model training or dependency change in final UI consolidation. CNN ingredient-region detection is a separate planned DL feature, not completed by this phase.

**Status:** Phase 2.5 implementation and reported acceptance complete within the private demonstration scope. Git staging review, commit, push and pull request remain pending; this report does not claim they have occurred. Exclude secrets, local configuration, data/model artifacts and temporary files from Git. Do not reuse previously exposed temporary credentials.

## OCR Localisation Integration — 13 December 2026

### Integration summary

- Integration branch: `integration/ocr-localisation`
- Base main commit: `56c4174`
- OCR source branch: `feature/ocr-localisation-improvements`
- OCR implementation commit: `7a429f5`
- OCR documentation commit: `b89d0af`
- Automatic merge completed without conflicts.
- Five documentation whitespace warnings identified.
- Phase 2.5 catalogue and image functionality preserved.
- No backend or database changes introduced by the OCR merge.

### Developer-confirmed device acceptance results

| Test | Result |
|---|---|
| OCR on clear ingredient labels | PASS |
| OCR on rotated labels | PASS |
| OCR on low-quality labels | PASS |
| Ingredient heading localisation | PASS |
| Extracted ingredient text accuracy | PASS |
| Deep-learning NOVA prediction | PASS |
| Barcode scanning | PASS |
| Food Explorer search and browsing | PASS |
| Automatic photographs and thumbnails | PASS |
| Photo credits dialog | PASS |
| Save to library | PASS |

**Device acceptance result: 11/11 passed.**

Previous Phase 2.5 verification:
- Backend regression: 156/156 passed.
- Device acceptance: 15/15 passed.
- Launcher self-test: passed.

These results demonstrate successful functional integration
within the tested scope. They do not establish a quantitative
OCR accuracy improvement across an independent benchmark dataset.

Combined Android build and unit tests: PASS.
Gradle BUILD SUCCESSFUL in 1s.
Final pull request remains pending.

## Catalogue product comparison — implementation candidate

- New branch: `feature/product-comparison`, based on merged OCR checkpoint `04fb518`.
- Food Explorer supports selecting two distinct non-conflicting products across searches and categories. Comparison uses the verified existing detail endpoint and validates each product identity.
- A separate comparison destination preserves the existing saved-library comparison. Source NOVA, quantity, serving size, nutrition basis, recorded 100g nutrient fields, ingredients and declared tags are displayed without ranking, unit conversion or imputation. Unknown and empty fields are distinguished; duplicate nutrient entries are not silently selected. Long source fields are bounded for display; full details remain in the product detail screen.
- Photographs use the existing origin-bound memory cache and bounded general-image endpoint, with sequential requests, no automatic retries and compact linked attribution. Placeholders remain if images are unavailable. Existing private demo session limits remain unchanged.
- No backend, database, OCR, streaming or ML modifications; no new dependency or telemetry. Selection is view-scoped, not stored as user history.
- Four new pure Kotlin model tests cover selection limits, identity conflicts, source units, missing/empty/invalid fields and duplicate nutrient entries. They passed in a local JVM assertion harness, not a full Android Gradle build. Android compile, real device acceptance and merge remain pending.

## Catalogue product comparison — compact UI refinement

- Developer screenshots confirmed product selection, a two-product comparison, photographs, recorded nutrient values and missing-data labels. Full device acceptance and Android build output remain pending.
- Overview and common nutrients now use a compact aligned field/Product 1/Product 2 table with one header per section. Ingredients and declarations retain wider two-column text layout. Product image cards retain existing photo validation and credits.
- Readable nutrient labels preserve source identifiers when aliases coexist. Explicit kcal and kJ fields remain distinct; the general energy field moves to additional fields only when both products have explicit energy data. Additional nutrients/source fields expand on demand; existing per-section display bounds remain.
- Source nutrition basis, original units, missing values and duplicate-entry warnings are preserved. No conversions, serving substitution, health ranking or new telemetry.
- Six model tests passed in a local JVM assertion harness (four original and two new grouping/alias tests). Full Android compilation and device UI testing remain pending. No backend, database or dependency changes.

## Catalogue product comparison — final verification

- Developer screenshot confirms both product images, aligned overview and nutrient tables, expanded additional fields, and ingredients/declarations with missing-data labels.
- Developer-confirmed final Android build and unit tests passed; the comparison acceptance checks listed below passed.
- Select/deselect; maximum two products; selection across categories; missing data; ingredients/allergens/additives; photo credits; back navigation; normal Explorer; existing library comparison; light/dark themes: 10/10 passed.
- Six pure Kotlin model tests previously passed in the offline JVM harness. No backend or database changes were introduced.
- Original source units and bases remain visible; unknown values are not imputed and no nutrition ranking is produced. Photographs remain subject to private demo cache, availability and session limits.
- Git review and pull request merge remain pending at this checkpoint.
- Future work: a separate context-aware product chatbot, using validated catalogue context and a suitable local language model. Not implemented in this milestone.

## IngrediScope AI — private product question-answering candidate

- Product comparison merged via PR #6 (`ba8fa6d`); local Qwen2.5-1.5B model on developer M5/16 GB Mac. Developer-confirmed probe: 11 offline tests and 7/7 synthetic routing cases passed; first request 1.18 s, subsequent 0.08–0.20 s; Ollama reported 1.1 GB loaded and 100% GPU. These are not end-to-end latency or general accuracy benchmarks.
- New opt-in `start-product-chat` launcher inherits private general-image mode, 30-minute deadline, host binding, loopback and analytics-off restrictions. Normal launcher disables chat. No production authentication or public exposure.
- `/chat/products` checks distinct product IDs/barcodes, retrieves each through existing read-only catalogue lookup, validates unique non-obsolete records and releases the DB connection before routing. Only the question is sent to loopback Ollama; catalogue values are rendered deterministically, with missing and shortened source fields labelled. No generated prose, recommendation, medical verdict or nutritional ranking.
- Supports recorded ingredients, NOVA, declaration tags, package quantity, serving size and nutrition basis. Numeric nutrient comparisons remain in the existing table. Each question is independent; transcript is held in the open Android dialog only. No chat persistence, analytics, cloud inference integration, database migration or model training.
- Request and answer bounds, single in-flight operation, 30 attempts per server session, 12 questions per dialog, bounded worker timeout, explicit error responses and no automatic retry. Local Ollama must be running with cloud disabled; the startup status checks the feature gate, not live inference.
- Eleven new offline backend tests passed against synthetic records and mocked dependencies; installer dry run/repeat verification and Android compile/live catalogue acceptance are separate checks. Actual Android and end-to-end integration remain pending.

### Chat interface refinement — 13 December 2026

- Developer-confirmed installation and Android build: successful (3 seconds); 20/20 targeted backend regression tests passed. Device screenshots show a live catalogue ingredients answer and the original dialog obscuring the question composer when the keyboard opens.
- Replaced the fixed-height modal with a full-window chat layout. System-bar and IME insets are applied to the root; only the transcript is weighted and scrollable, with the composer outside it. New messages scroll without moving keyboard focus. Added message bubbles, three initial question suggestions, pending indicator, keyboard Send action, and dark-green filled Ask AI and Send buttons with white text. Draft input remains available while an answer is pending; concurrent sends are prevented.
- Existing catalogue answer validation, local-only routing, API contract, 12-question dialog cap, private session restrictions and transient chat history unchanged. No backend, database, model or dependency changes. Actual Android compilation and keyboard/device acceptance of the refined layout are pending.

### Question-specific answer refinement — 13 December 2026

- Developer screenshot confirms full-window chat and visible composer after the previous UI update. The question “Which one has milk?” was routed to the generic ingredients topic and repeated Portuguese source text and product identifiers instead of answering directly.
- Added a conservative explicit ingredient-question route for milk, soy, wheat, egg and peanut. It recognizes a bounded set of full-question patterns and uses recorded allergen tags and ingredient-text mentions as evidence, not as a safety verdict. Missing, empty and unmatched fields do not establish absence. A product name alone is not proof of its ingredient list.
- Prefer available English ingredient text; preserve other source languages when no English field is available, with one exact reviewed Portuguese phrase translated and clearly identified. Other questions continue through the existing local Qwen topic router. Removed repeated GTIN and product legends from answers; retain product names and concise source note.
- Existing endpoint schema, private access and request limits, Android UI, database, model and dependency versions remain unchanged. No unrestricted generated answer or general translation system added.
- Offline tests: 16 chatbot cases passed, including five new regression cases for direct question routing, the reported screenshot, missing evidence, original language preservation and English preference. Live API/device answer verification pending.

### Recorded nutrient questions and bounded follow-ups — 13 December 2026

- Developer screenshot confirms the earlier direct milk-question refinement returned evidence from the recorded ingredient and allergen fields. The subsequent question about protein was incorrectly routed to package quantity.
- Added explicit factual nutrient-question routing and server-side parsing of the existing `nutrients_json` contract (name, unit, 100g and serving). Supported fields include protein, carbohydrates, sugars, added sugars, fat, saturated fat, fibre, salt, sodium and calcium. Original values, units and source measurement basis are retained; missing, ambiguous and malformed entries are not imputed or converted. No dietary advice, ranking, intake targets or safety verdicts are generated.
- A bounded nutrient-context enum enables follow-ups referring to the first or second product, or the serving versus 100g field. Context is held only in the open Android chat, validated server-side and cleared after non-nutrient answers or errors. No persistent conversation state or arbitrary prior message text is sent. The local model remains responsible for supported broad-topic routing; the new factual routes use deterministic rendering.
- Existing catalogue identity checks, private access gates, session bounds and research-analytics-disabled behavior are retained. No new model, data, dependencies or database changes.
- Offline chatbot regression: 22 tests passed, including six new nutrient and follow-up cases. Live Android build and actual catalogue nutrient verification pending.

### Final chatbot acceptance and college demonstration runbook — 13 December 2026

**Status:** implementation accepted for the private college demonstration; Git commit, review and merge pending. Developer-provided terminal logs record 31/31 targeted offline backend tests (22 chatbot, 9 general photographs; 0.011 s), launcher self-test PASS, and Gradle `:app:testDebugUnitTest :app:assembleDebug` BUILD SUCCESSFUL (1 s, 47 tasks, 2 executed and 45 up-to-date). The launcher self-test uses fixtures and does not contact live services. Earlier Phase 2.5 suite: 156/156 before the chatbot changes; not rerun in this final targeted suite. Live model probe: 7/7 synthetic routing cases and 11/11 offline probe tests. No independent OCR/LLM accuracy or end-to-end performance benchmark is claimed.

Developer-confirmed device acceptance: 12/12 PASS.

| Check | Result |
|---|---|
| Ask AI button and full-screen chat | PASS |
| Keyboard does not hide input | PASS |
| Ingredient questions | PASS |
| Specific ingredient questions | PASS |
| NOVA questions | PASS |
| Numeric nutrient questions | PASS |
| Contextual follow-up questions | PASS |
| Product numbering matches comparison screen | PASS |
| Unsupported questions handled | PASS |
| Missing information is not fabricated in tested cases | PASS |
| Closing and reopening chat | PASS |
| Existing product comparison | PASS |

The final architecture uses the local Qwen2.5-1.5B model as a bounded topic router; factual answers are assembled from validated PostgreSQL records. Some specific ingredient and nutrient questions are routed deterministically without LLM inference. No claim of arbitrary generative answers, unrestricted translation, personal health advice or complete multi-turn memory. Nutrition source bases and units are retained without conversion or ranking. Follow-ups remember the nutrient and basis, not a persistent single-product selection. An absent source entry does not establish absence. Chat history is transient. No cloud model/API key, database migration, additional training, persistent analytics or public deployment was added. Research analytics remain disabled; Mobile Insights uses development fixtures.

#### College demo: prerequisites and startup (Mac + Android)

Use the verified chatbot branch until merged, then the updated main branch. Keep the installed debug APK matching the backend. The existing `.venv-integration`, trained DistilBERT weights, populated local PostgreSQL container and downloaded Ollama model must be available. The launcher does not provision a missing database or model. Use only trusted, authorized private tailnet devices; no public Funnel, port forwarding or public Ollama binding.

1. Open Docker Desktop and Tailscale on the Mac; ensure Tailscale is connected on both Mac and phone. `tailscale status` confirms connection; internet is needed for remote connectivity and new OFF photographs. Connect the Mac to power and keep its lid open.
2. Terminal 1: if an Ollama service is already running, confirm it was launched in local-only mode; otherwise quit the existing Ollama app/service cleanly before starting. Do not start two copies. Run:

   ```bash
   OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve
   ```

   Keep the terminal open. In a separate terminal, `ollama list` should include `qwen2.5:1.5b`. Do not download it again if already present.
3. Terminal 2:

   ```bash
   cd ~/Developer/food-facts-project
   .venv-integration/bin/python -m src.integration.phone_demo start-product-chat
   ```

   The launcher checks the existing local Docker context and database, starts PostgreSQL if its existing container is stopped, loads FastAPI/DistilBERT on loopback port 8000, configures private foreground Tailscale HTTPS Serve, checks catalogue and fixture endpoints, and enables general images and chat. Wait for `READY: private product chat and general catalogue images`. The chat readiness check verifies the gate, not actual Ollama inference; ask one supported broad-topic question before presenting.
4. On the debug Android app, use the configured private HTTPS server origin printed by the launcher (not localhost or the emulator address). Check product search, a photograph, a two-product comparison, an ingredient/NOVA question, and a factual nutrient follow-up before presenting. Keep both service terminals open. Previously cached photos may be faster; source photos can be unavailable. Do not submit personal or sensitive questions.
5. The image/chat demonstration ends automatically at its existing 30-minute deadline, set just before API launch. The session has a 12-attempt general-image preparation cap, 30 chatbot request attempts per server session and 12 submitted questions per open chat. These limits remain unchanged. Start shortly before presenting, and stop/restart normally if another session is required; do not repeatedly restart to bypass upstream cooldowns. Ollama can remain running between sessions.

#### Troubleshooting and shutdown

- Existing launcher: run `.venv-integration/bin/python -m src.integration.phone_demo status` from the project root. `status` is a general API/database/private HTTPS readiness check, not a model probe. To request shutdown, run `.venv-integration/bin/python -m src.integration.phone_demo stop` and confirm completion in the launcher terminal.
- Port 8000 occupied: `lsof -nP -iTCP:8000 -sTCP:LISTEN`; inspect the actual PID with `ps -p PID -o pid,command` (substitute PID). Terminate only a confirmed old project Uvicorn process, gracefully, then recheck. Do not kill unrelated services. For an existing Serve configuration inspect `tailscale serve status`; do not reset unrelated proxies.
- Port 11434 occupied: inspect with `lsof -nP -iTCP:11434 -sTCP:LISTEN`; reuse a confirmed local-only Ollama service or quit it normally first. Do not start a second server or expose it on a public interface.
- Shut down with Ctrl+C in Terminal 2, then Ctrl+C in Terminal 1 if Ollama was started there. The launcher cleans up owned services; pre-existing PostgreSQL, Docker Desktop and Tailscale may remain running. No data deletion is required. No APK rebuild, dataset load or model training is required for normal restart.
