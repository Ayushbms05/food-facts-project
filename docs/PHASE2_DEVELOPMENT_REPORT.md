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
