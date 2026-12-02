# Food Facts — Real-time Big Data Analytics Pipeline

**Living technical report | Revision 0.27 | 2 December 2026 | I11.1 user-confirmed; I11.2 integrated API-derived synthetic analytics prepared**

Repository: `Ayushbms05/food-facts-project`  
Development branch: `feature/bda-dl-integration`  
Canonical report: `docs/STREAMING_PIPELINE_REPORT.md`

## 1. Scope and baseline

This is a separate implementation report for the streaming analytics pipeline. The existing `docs/BACKEND_DEVELOPMENT_REPORT.md` (revision 0.21) records the serving backend; `docs/BDA_DL_EVALUATION_FINDINGS.md` records the earlier research. Neither is replaced by this report. I8 local backend tests are complete: 4,693,098 accepted OFF records in PostgreSQL, existing DistilBERT original-mode inference, 67 HTTP regression cases, 540 correct measured concurrent requests, and one controlled PostgreSQL outage recovered in 6.747291 seconds. These are prior user-supplied measurements, not streaming results. The user confirmed the backend checkpoint was pushed, but did not supply its commit hash. Member 3 is still developing the Kotlin/XML application; I9 is deferred and will run in parallel. No changes to the mobile branch or model are proposed.

The serving path retrieves a product by barcode or predicts NOVA from explicit ingredient input. It does not need Kafka or Spark Streaming to return a result. The new pipeline answers usage questions: frequency of scans, catalogue misses, ambiguous barcodes, recorded and predicted NOVA distributions, OCR validation outcomes and event rates. A simple SQL event table would suffice for a small app; Kafka and Spark Streaming are selected here for a meaningful academic demonstration of event collection, independent processing, partitioning, time windows, checkpoints and replay.

## 2. Proposed architecture and privacy boundaries

```text
Existing:  Android -> FastAPI -> PostgreSQL / DistilBERT -> response
Planned:   Python simulator (then consented Android events)
                   -> event ingestion / producer -> Kafka
                   -> Spark Structured Streaming
                   -> historical Parquet + separate PostgreSQL analytics schema
                   -> Streamlit dashboard
```

Keep analytics out of the critical serving path. An unavailable analytics service must not prevent basic barcode retrieval or model predictions. Event delivery guarantees, retries, acknowledgement behavior and any loss tradeoffs will be defined and tested before FastAPI integration; no end-to-end exactly-once promise. Initially use synthetic events, label their origin explicitly, and keep benchmark/API documentation requests out of actual usage counts. Later mobile events require consent and a validated minimal schema. No user identifiers, raw ingredient text, raw label images, or precise location by default. Separate recorded and predicted NOVA; missing labels remain null. Counts describe scan activity, not consumption, health outcomes, unique people or population prevalence. Use event ID, version, UTC timestamp, event type and permitted outcome metadata. Actual schema and topic names for the full pipeline are not yet frozen. Plan duplicate handling, late-event policy, checkpoints, replay, retention, access controls and separate analytics roles.

## 3. Roadmap

| Step | Scope | Status |
|---|---|---|
| I10.1 | Local Kafka broker, topic, three-message producer/consumer/replay pilot | Verified complete |
| I10.2 | Versioned event schema, native Python producer/consumer, simulator, controlled FastAPI event ingestion | Verified complete |
| I10.3 | Spark Kafka connector, streaming parse/validation and time-window aggregation | I10.3a–c2 verified complete; UUID reporting correction verified |
| I10.4 | Historical Parquet and PostgreSQL analytics schema, idempotent persistence | I10.4a–b verified complete |
| I10.5 | Streamlit dashboard using measured results | Reader and dashboard verified; corrected layout user-confirmed |
| I10.6 | Incremental snapshot publication, then performance, lag and recovery tests | I10.6a–c and I10.6d.1–2 verified; I10.6d.3 prepared |
| I9/I11 | Mobile integration and final demonstration | Android in parallel; final tests pending |

## 4. I10.1 — Local Kafka infrastructure (prepared)

**Why:** test the broker independently before introducing the producer library or Spark connector. A broker stores events; a topic names a stream; partitions are separate ordered logs; an offset identifies a record within a partition. The first pilot intentionally uses a single partition so that exact offset and payload order can be checked. Later parallelism experiments may use more partitions. A single broker is not a resilient distributed cluster.

### 4.1 Configuration

Use `infra/compose.kafka.yaml` as a separate Docker Compose project `foodfacts-streaming`; retain existing `infra/compose.yaml` unchanged. Official Apache JVM image `apache/kafka:4.1.2` (deliberately pinned, not latest), ARM64 image available according to Docker Hub. One combined KRaft broker/controller, fixed nonsecret cluster ID, internal listener `kafka:19092`, host listener `127.0.0.1:9092` bound to local host only, controller listener inside the Compose network. PLAINTEXT is suitable only for this isolated local pilot, not public or production exposure. Internal topic replication factor 1, auto topic creation disabled, 24-hour retention target (segment cleanup is not instantaneous), named `kafka_data` volume at `/var/lib/kafka/data`. Initial JVM heap 512 MiB; container limit 1536 MiB, one CPU; health check runs a broker metadata command with bounded tool heap. These are conservative initial choices, not measured optimal settings. The earlier Mac preflight showed 16 GiB RAM and Docker VM approximately 4 GiB with two CPUs; verify current resources. Do not run the full Spark ETL or model benchmark concurrently. No ZooKeeper, new JVM on the host, or extra Python libraries required for I10.1. The Kafka image includes its own Java runtime.

### 4.2 Setup and test commands (repository root)

```bash
cd /Users/ayush/Developer/food-facts-project
git status -sb
docker info --format 'Engine: {{.OSType}}/{{.Architecture}}; CPUs: {{.NCPU}}; RAM bytes: {{.MemTotal}}'
docker compose -f infra/compose.yaml ps
lsof -nP -iTCP:9092 -sTCP:LISTEN
# No output from lsof is expected if the port is unused.
mkdir -p src/streaming docs
cp ~/Downloads/compose.kafka.yaml infra/compose.kafka.yaml
cp ~/Downloads/test_i10_1_kafka.py src/streaming/
cp ~/Downloads/STREAMING_PIPELINE_REPORT_v0.1.md docs/STREAMING_PIPELINE_REPORT.md
docker compose -f infra/compose.kafka.yaml config --quiet
docker compose -f infra/compose.kafka.yaml pull kafka
docker compose -f infra/compose.kafka.yaml up -d --wait --wait-timeout 180 kafka
docker compose -f infra/compose.kafka.yaml ps
.venv-integration/bin/python -m src.streaming.test_i10_1_kafka
```

Use the existing repo location if different. Stop on unexpected branch, port conflict, config/pull/start error or unhealthy broker. Inspect only Kafka logs with `docker compose -f infra/compose.kafka.yaml logs --tail=100 kafka`. Never paste secrets or run `down -v`. Kafka can be stopped with `docker compose -f infra/compose.kafka.yaml stop kafka` and restored using `up -d --wait kafka`; no volume deletion. Stop Uvicorn if not needed to free resources; PostgreSQL can remain idle. No change to the serving API, original datasets, PostgreSQL schema or model.

### 4.3 Verification plan

`src/streaming/test_i10_1_kafka.py` uses Python standard library and Docker CLI. Checks container health, actual image architecture, and host TCP reachability. Creates a fresh uniquely named `food-scan-smoke-<suffix>` topic with one partition and replication factor one, checks topic description, publishes three labelled synthetic JSON smoke-test messages with UUIDs, UTC timestamps and sequence numbers (producer acks=all). Reads partition 0 explicitly from offset 0 twice; compares each decoded message and offset exactly to the published payloads. The second read demonstrates replay of retained messages, not checkpoint recovery after a broker failure. Output `data/backend/streaming/i10_1_kafka_report.json` is exclusive and inherits the existing local generated-data ignore rule (verify before Git). Reports image ID, container ID, topic metadata, both reads and elapsed CLI wall time; not an event latency or throughput benchmark. Host TCP check does not prove native Kafka protocol/advertised listener compatibility; that follows in I10.2 with a native Python client. No Spark execution at this step. Smoke topic is separate from future analytics topics. Preserve any partial topic on failure; a subsequent run without a completed report uses a new topic. Do not delete topics or volumes blindly.

Expected final line: `SUCCESS: Kafka topic, three messages and replay verified.`

### 4.4 Evidence and limitations

At preparation: Compose YAML structure and cluster ID length checked; Python syntax compiled. Official Kafka 4.1.2 Docker examples and formatter implementation inspected. Docker executable unavailable in authoring container, so actual image pull, configuration acceptance, broker startup, health checks, producer/consumer execution and persistence remain unverified. No streaming metrics claimed. User will provide local output. After successful pilot, update this report with observed environment, topic, offsets, replay and any failures, then selectively stage Compose, test source and report; keep generated reports local, do not merge mobile/main. Next I10.2 native client and event schema, then Spark connector matching installed Spark 4.1.4 after verifying package availability.

## 4.5 I10.1 — Observed results (29 November 2026)

Initial preflight: user switched to `.venv-integration`; Git showed integration branch tracking origin with clean working tree; Docker daemon was unreachable and no port 9092 listener was reported. Docker became operational before the successful subsequent commands (exact restart action not supplied). Compose configuration validation succeeded. Image pull took 29.3 s; named volume and separate network created; container became healthy in 6.6 s. Actual Kafka image `apache/kafka:4.1.2`, platform linux/arm64, image ID `sha256:5cc2a2fd93fa2687b44015eee04fb2c3edd9e526bd64bf8bec5ff1e268772e0e`, container ID `2cf9d9ba44b8d2c8dc85737b1954ea13e5ee2d4b0d7ce25c77abd61285ebccfd`. Host listener 127.0.0.1:9092 TCP reachable. Topic `food-scan-smoke-6ac8fb00031e`, topic ID `ytmCKSZmQmGcOtyAYcc6tg`, one partition, leader and in-sync replica 1, replication factor 1, min ISR 1, retention.ms 86400000. Three synthetic smoke events published; offsets 0, 1, 2, first and second reads each exactly matched payloads. Event UUIDs in order: `114c1a5a-a2d9-4952-b55b-b0a7009b754e`, `4673c2a6-ad8d-4be1-8c2c-63a776fbc4f8`, `fae6a205-0ca5-4920-b9bd-900341c3c9b1`. Elapsed 6.032255834 s including CLI startup, not message latency. Report `data/backend/streaming/i10_1_kafka_report.json`. Kafka protocol verified inside container, host TCP only. No broker restart, load test, Spark, backend or Android integration. Docker resource statistics and simultaneous PostgreSQL health not supplied; measure before adding Spark. I10.1 verified within scope; Git checkpoint pending. Preserve volume and smoke report.

## 4.6 I10.2a — Native Python Kafka protocol and versioned scan-event pilot (prepared)

Purpose: verify the host's advertised listener and real Kafka protocol from the same native Python environment used by FastAPI, then test a small explicit event contract before touching the serving API. Use `requirements-streaming.txt` with `confluent-kafka==2.16.2` (selected pin; CPython 3.12 macOS ARM64 wheel verified on PyPI). Install only in existing `.venv-integration`, check pip dependencies, not Spark environment. Native Kafka client supplies producer, consumer and admin APIs. No host Java requirement. Keep Kafka healthy; no live PostgreSQL/model/API requests. Source files `src/streaming/scan_event_schema.py`, `src/streaming/test_i10_2a_native_kafka.py`.

Schema version 1, pilot accepts synthetic origin only. Fields exactly `schema_version`, `event_id` (canonical UUID4), `event_time` (UTC ISO 8601 milliseconds), `origin`, `event_type`, `gtin14`, `status`, `recorded_nova`, `predicted_nova`, `input_source`. Barcode events allow found/not_found/ambiguous/invalid_barcode/database_unavailable; invalid barcode represented as null rather than retaining arbitrary raw input; otherwise canonical checksum-valid GTIN14 required. Recorded NOVA 1–4 or null only when found; predictions absent. Prediction events allow predicted/needs_review/invalid_ingredients/model_unavailable, manual or OCR source; barcode and recorded NOVA null, predicted NOVA 1–4 required only on success. Missing labels remain null. This deliberately does not correlate prediction and scan events, count unique people, or collect raw ingredients, images, identifiers or locations. Future real mobile origin and consent enforcement require a reviewed contract extension. Version 1 is a pilot contract, not a frozen public API.

12 synthetic fixtures based on previous API tests (not live lookups): eight barcode events (3 found, 2 not_found, 1 ambiguous, 1 invalid_barcode, 1 database_unavailable), four prediction events (2 predicted, 1 needs_review, 1 invalid_ingredients). Two repeated scans of same known barcode use distinct event IDs; repeated activity is not a duplicate delivery. 14 invalid-schema mutations checked separately; includes unknown fields, malformed timestamp/ID, wrong checksum, incorrect label/status, boolean labels and real/mobile origin. All schema self-tests and syntax compilation passed in authoring environment. Native broker test not yet run.

Native admin metadata must report one broker at 127.0.0.1:9092. Create uniquely named `food-scan-pilot-<suffix>` with three partitions, replication factor 1, 24-hour retention and min ISR 1; keep old smoke topic separate. Explicit round-robin partition assignment (four messages per partition) is for deterministic teaching/verification, not production key routing; message key is event UUID. Producer uses idempotence and acks=all, flush bounded, delivery callbacks must confirm exact expected partition/offset and zero errors. Two consumers explicitly assign each partition from offset zero, no automatic commits, check low/high watermarks (0,4) and all 12 keys, coordinates and payloads against published events; second replay equals first. Global order across partitions is not assumed. Single broker and bounded fixtures; no end-to-end exactly-once guarantee, restart test, consumer-group checkpoint recovery, measured throughput or real activity. Report `data/backend/streaming/i10_2a_native_kafka_report.json` written exclusively after successful verification; includes full event records for later reconciliation, topic and client versions, counts and timings. Preserve pilot topic within retention, do not rely on it indefinitely for future tests. No automatic topic deletion or retry into same topic. New run requires preserving prior report first.

```bash
# Git checkpoint for I10.1 first; stage only files listed in response.
# Then copy the two scripts and requirements file into repo.
.venv-integration/bin/python -m pip install --only-binary=:all: -r requirements-streaming.txt
.venv-integration/bin/python -m pip check
.venv-integration/bin/python -m src.streaming.scan_event_schema
.venv-integration/bin/python -m src.streaming.test_i10_2a_native_kafka
```

Next: after native protocol succeeds, construct controlled synthetic events from actual verified HTTP responses, then introduce a separate opt-in ingestion interface with delivery failure behavior. Spark connector/stream processing follows, with checkpoint and output design. No changes to current FastAPI or mobile branch in I10.2a.

## 4.7 I10.2a — Observed native Kafka results (29 November 2026)

User-supplied terminal output confirms `pip check` returned no broken requirements; all 12 valid schema fixtures and 14 invalid cases passed. Both PostgreSQL and Kafka were healthy. Docker stats snapshot before native test: Kafka CPU 0.85%, memory 447.8 MiB / 1.5 GiB (29.15% as reported), 103 PIDs; PostgreSQL CPU 3.32%, memory 71.65 MiB / 3.825 GiB (1.83%), six PIDs. Combined reported usage 519.45 MiB; excludes other VM/native process overhead, not sustained load or capacity evidence. No resource allocation change recommended yet.

Native client metadata verified the advertised host listener at 127.0.0.1:9092. Fresh topic `food-scan-pilot-f4b3ade0445c`, three partitions, replication factor 1, retention.ms 86400000. All 12 deliveries acknowledged, four per partition, offsets 0–3; both consumer passes verified keys, offsets and payloads. Counts: barcode_scan 8, nova_prediction 4; found 3, ambiguous 1, not_found 2, invalid_barcode 1, database_unavailable 1, predicted 2, needs_review 1, invalid_ingredients 1. Elapsed 0.665457542 seconds including pilot operations, not a throughput or latency benchmark. Report `data/backend/streaming/i10_2a_native_kafka_report.json`. The report prints client_version `2` (not a complete version), librdkafka_version `2.16.0`. The previous script indexes `version()[0]`; the exact Python distribution version is not established by the output, so obtain `importlib.metadata.version("confluent-kafka")` and use that method in new scripts. Do not overwrite old evidence. All events synthetic fixtures, no live API calls or user scans. No consumer commits, restart or end-to-end delivery guarantee. I10.1 Git checkpoint not yet confirmed in supplied logs; stage verified Kafka files together with I10.2a schema, native test, requirements and this report if still uncommitted. No new backend or Android changes.

## 4.8 I10.2b — Generate events from live API responses (prepared)

Purpose: simulator calls existing localhost FastAPI v0.3.0 and maps real response metadata to the existing synthetic-only version 1 event schema. This is not automatic backend capture or mobile telemetry. Reuse previously verified `benchmark_i8_8_backend.py` HTTP helpers and `catalogue_lookup.normalize_barcode` to avoid changing established behavior. Run health and API version preflight, then 15 serial controlled requests: nine barcode scans (six established lookup fixtures, invalid barcode, 12-digit alias of known code, repeat of absent code), four original manual predictions, one reviewed suspicious OCR and one reviewed symbol-only OCR. Check established statuses, response row counts, original model metadata and scores within 0.1 percentage point, and alias/repeated absent response digest equality. Read actual recorded_nova only for found, actual predicted_nova only for successful inference; invalid barcode becomes null; require API and canonical request key agree. Input source from validated request, cross-check on successful predictions. Never copy full response, raw ingredient text, raw invalid barcode or images into event/report. Generate unique UUID4 per request including repeat/alias scans and UTC time at mapping. Expected healthy workload: found 5, not_found 2, ambiguous 1, invalid_barcode 1; predicted 4, needs_review 1, invalid_ingredients 1. No intentional outage or fabricated unavailable outcomes. Unexpected responses stop before publication; verify health before and after.

Script `src/streaming/test_i10_2b_api_events.py` first runs four positive/four negative mapping self-tests. After all API calls pass, creates a fresh `food-scan-api-<suffix>` topic, three partitions, five messages per partition via explicit round robin, replication factor 1 and 24h retention. Require acknowledgements with expected partition/offset, consume all messages and replay exactly, verify watermarks (0,5), keys, payloads and counts. Capture actual installed distribution version using importlib.metadata; preserve existing reports. Save exclusive `data/backend/streaming/i10_2b_api_events_report.json` with per-case HTTP status/time and minimal event, consumed coordinates, summary and limitations. Failed publishing can leave a partial topic, never blindly delete/reuse it. No PostgreSQL writes, model changes, new dependencies or FastAPI modifications. New script syntax and eight mapping self-tests passed in authoring environment; live HTTP/Kafka execution pending. Event delivery from the simulator is not coupled to serving requests; subsequent I10.2c will introduce a separately opt-in ingestion endpoint, bounded acknowledgements and failure behavior, before Spark. The pilot topic expires under retention; create fresh controlled inputs for later streaming tests rather than relying on old offsets.

```bash
# Terminal 1, healthy PostgreSQL and Kafka:
.venv-integration/bin/python -m uvicorn src.integration.food_api:app --host 127.0.0.1 --port 8000
# Terminal 2:
.venv-integration/bin/python -m src.streaming.test_i10_2b_api_events --self-test
.venv-integration/bin/python -m src.streaming.test_i10_2b_api_events
```

## 4.9 I10.2b — Observed API-derived Kafka results (29 November 2026)

User supplied successful terminal output: all eight mapping self-tests, 15 actual HTTP responses and health checks passed against API 0.3.0. Nine barcode requests (five found, two locally not_found, one ambiguous, one invalid_barcode); six prediction requests (four predicted, one needs_review, one invalid_ingredients). Topic `food-scan-api-c441766ea273`, three partitions with five acknowledged messages each, both native read and replay verified. Python client 2.16.2, librdkafka 2.16.0. Elapsed 1.123780458 s for the complete experiment, not a throughput benchmark. Report `data/backend/streaming/i10_2b_api_events_report.json`. All event origins synthetic, no actual mobile users; simulator published directly, not automatic backend capture. Healthy dependencies only. No consumer offset commits or scan/prediction correlation. Previous streaming Git checkpoints not confirmed by supplied output. Preserve the report and topic until retention expires; do not assume messages retained forever.

## 4.10 I10.2c — Opt-in HTTP ingestion and Kafka fault isolation (prepared)

Add three streaming-only files: `scan_event_ingestion.py`, `event_api.py`, `test_i10_2c_event_ingestion.py`. The separate Uvicorn entrypoint imports the existing serving app and adds an APIRouter with POST /scan-events; original serving source and version 0.3.0 unchanged. No automatic event capture from GET /products or POST /predict. Existing startup still requires PostgreSQL; Kafka producer is lazy, so Kafka is not an application startup dependency. Validate exact version 1 synthetic-only schema; reject extra fields, real origin, invalid UUID/timestamp/GTIN and inconsistent NOVA. Client-submitted outcomes are not independently authenticated; not a trusted mobile telemetry interface. No personal fields/raw text retained. Local loopback only; no release/LAN/public deployment, authentication or consent support yet.

Topic `food-scan-ingest-v1` (override `FOOD_SCAN_TOPIC` in both terminals if a new isolated run is necessary), three partitions, RF1, retention 24h. Create if absent, verify metadata and refuse any nonzero initial offsets. Existing broker has auto-create disabled. Shared lazy native producer, one lock with 1 s acquisition timeout, 3 s message timeout and bounded 4 s flush, idempotent producer/acks all. Key by UUID, natural partition selection, not fixed balanced partition counts. HTTP202 only with confirmed successful delivery callback and nonnegative Kafka coordinates; HTTP400 invalid event; HTTP422 invalid request shape via existing handler; HTTP503 event_delivery_unconfirmed for failure/busy/timeout. HTTP503 cannot generally prove no record was stored. No automatic HTTP retries or outbox, so events may be lost or duplicated on client retry; event IDs enable later deduplication. Acknowledgement is not end-to-end exactly-once or durable multi-broker replication. No request body size/rate limits; local pilot only.

Test: collect 15 new real API response-derived synthetic events, POST each to ingestion and verify acknowledgement ID/topic/coordinates. Eight malformed events must be rejected and topic count remains 15. With explicit `--confirm-local-outage` and exclusive use of local Kafka, stop only kafka service, verify HTTP503 for one new event, confirm health and known lookup, milk prediction, OCR review fingerprints unchanged. Finally start same container (`start --wait --wait-timeout 180 kafka`), wait 3 s for reconnect, send one fresh synthetic event, verify serving unchanged, read/replay exactly 16 acknowledged events and compare all coordinates/keys/payloads/watermarks; no failed-outage record expected in this controlled stop-before-send experiment. Do not delete volumes/topics or blindly retry if a partial topic remains. If interrupted manually restore Kafka via start command. No Uvicorn restart during outage. A failed reconnect check is evidence to investigate, not a reason to recreate the broker. Exclusive report `data/backend/streaming/i10_2c_event_ingestion_report.json`; count distribution not assumed balanced. Python compilation and mock FastAPI route checks passed: success, four invalid inputs, callback error, pending timeout, subsequent success. Live Kafka, Docker and full existing app unavailable in authoring environment; actual test pending. No model/database or mobile branch changes.

```bash
# Terminal 1 (stop prior Uvicorn first)
.venv-integration/bin/python -m uvicorn src.streaming.event_api:app --host 127.0.0.1 --port 8000
# Terminal 2 (only if no other Kafka users)
.venv-integration/bin/python -m src.streaming.test_i10_2c_event_ingestion --confirm-local-outage
# If interrupted:
docker compose -f infra/compose.kafka.yaml start --wait --wait-timeout 180 kafka
```

Next: after successful ingestion, verify Spark 4.1.4 Kafka connector coordinates against official documentation and run bounded streaming pilot with fresh events, explicit schema and isolated checkpoint. No need to wait for Android.

## 4.11 I10.2c — Initial execution stopped at partition readiness (29 November 2026)

User supplied traceback from `test_i10_2c_event_ingestion --confirm-local-outage`: `KafkaError{code=NOT_LEADER_FOR_PARTITION,val=6,str="Failed to get watermark offsets: Broker: Not leader for partition"}`. Failure was at the initial `watermarks()` call (line 50 of original script), after topic creation/metadata check and before `collect()`, event publication, invalid-event requests or broker stop. No events were published by this attempt; no outage, report creation or destructive action was reached. Topic may already exist; its current offsets and leaders remain to be verified. Kafka protocol error 6 is retriable; topic creation/metadata propagation or transient leader readiness is a likely explanation, not a confirmed root cause. Persistent leader/listener problems require inspection, not volume deletion.

Revised `test_i10_2c_event_ingestion_v2.py` is distributed for replacement of canonical `src/streaming/test_i10_2c_event_ingestion.py`. Before reading watermarks, request fresh topic metadata, require exactly partitions 0/1/2 and one replica each, and require each leader to belong to the replica and in-sync sets. Retry selected transient Kafka read errors (3, 5, 6, 7 and local timeout -185) or temporarily absent leader metadata with one-second bounded backoff within a 30-second read-readiness budget. Each network read has at most five seconds or remaining budget; client creation/close may add overhead. Reopen read-only consumers on retry; unexpected errors and invalid topic shape remain fatal. Explicit uncached watermark reads; retain strict zero initial watermark check, exact final count/offset/payload/key assertions, and no publication retries. Recheck readiness after broker restart and before replay. Existing serving and ingestion source, broker configuration, topic and volume remain unchanged. The current test can be retried with the existing topic if empty; if nonempty, preserve it and select a fresh `FOOD_SCAN_TOPIC` in both terminals, restarting Uvicorn only before the next experiment. Do not restart it during the outage itself. Inspect topic with `docker compose -f infra/compose.kafka.yaml exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:19092 --describe --topic food-scan-ingest-v1`; inspect `logs --tail=100 kafka` if repeated readiness failure.

Python syntax compilation and four mocked retry-helper scenarios passed (error 6/absent leader then success, error 5 then nonzero offsets returned unchanged, deadline failure, non-retriable error propagated). Kafka and the installed native client are unavailable in authoring environment; actual metadata/offset behavior and all I10.2c HTTP/outage assertions remain unverified. The test still requires explicit local outage confirmation and exclusive use of the broker. No new experiment result or successful checkpoint claimed. The earlier I10.2b results stand unchanged.

References: https://kafka.apache.org/40/design/protocol/ (error 6 retriable); https://docs.confluent.io/platform/current/clients/confluent-kafka-python/html/index.html (PartitionMetadata and watermark API).

## 4.12 I10.2c — observed event ingestion and recovery (completed)

The user supplied successful topic description and corrected test terminal output. Topic `food-scan-ingest-v1` (ID `zQWjHiBLRheTvreEvTBEgA`), three partitions, replication factor 1, min ISR 1 and retention 86400000 ms; each partition leader, replica and ISR was broker 1. Initial watermarks zero; 15 live API responses mapped and acknowledged by POST /scan-events; eight invalid events rejected with no extra records. During explicit local broker stop the expected producer disconnect/refused-connection logs appeared. Event HTTP503 `event_delivery_unconfirmed` after 3008.393291 ms; health, product, prediction and validation checks remained unchanged. Same container `2cf9d9ba44b8d2c8dc85737b1954ea13e5ee2d4b0d7ce25c77abd61285ebccfd` restarted, Compose displayed healthy in 6.6 s; one new event acknowledged after recovery. All 16 acknowledged events replay verified twice. Python client 2.16.2. Partition counts 0:7, 1:6, 2:3. Type counts: barcode_scan 10, nova_prediction 6. Status counts: found 6, ambiguous 1, not_found 2, invalid_barcode 1, predicted 4, needs_review 1, invalid_ingredients 1. The earlier readiness error no longer blocked the run; exact cause was not isolated and successful run does not prove retry branch was exercised. No extra event observed in this outage test; HTTP503 does not universally prove non-delivery. Key-based routing is not expected to balance such a small sample exactly. I10.2 complete within synthetic, local scope. No automatic capture, real user consent, auth, durable outbox, consumer commits or end-to-end exactly-once guarantee. Report `data/backend/streaming/i10_2c_event_ingestion_report.json` (script saves full records and acknowledgements, console omits these). Git checkpoint recommended; prior streaming push remains unconfirmed. Preserve canonical corrected test script and all verified evidence.

## 4.13 I10.3a — bounded Spark Structured Streaming Kafka connector pilot (prepared)

Objective: connect existing Spark 4.1.4 in `.venv` (not `.venv-integration`) to Kafka and independently verify all 16 stored HTTP-ingested events against the I10.2c JSON report, including partition/offset, key, event UUID and full validated payload. Reuse local Java 17, no Spark upgrade, no Python Kafka library in the Spark environment. Official 4.1.4 Kafka integration guide specifies JVM dependency `org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.4`; download via Spark/Ivy on first invocation. Native Kafka broker 4.1.2 does not need the same version number as Spark. No model or PostgreSQL needed; stop Uvicorn and other publishers for this isolated test, keep Kafka running. PostgreSQL may remain idle. No new messages, topic mutation, commits or volume deletion. Source has 24-hour retention setting, so old messages may expire; fail rather than skip missing data or republish into original topic. Reference report must include `records` with partition, offset and event. Exact source hash captured.

Script `src/streaming/test_i10_3a_spark_kafka.py`. Spark local[2], driver 2g, three shuffle partitions, UTC session, `readStream.format("kafka")`, host listener, explicit offset zero for partitions 0/1/2, failOnDataLoss=true, maxOffsetsPerTrigger=6 (rate hint, actual batch sizes recorded). `availableNow=True` processes available input and terminates automatically, not a long-running stream. Write raw Kafka coordinates, key/value text and Kafka timestamp to isolated Parquet with a unique per-run checkpoint and output path under `data/backend/streaming/i10_3a_connector_<suffix>/`. Query wait 120 s after start; startup/package resolution is not included in that limit. Preserve partial output after failures. Verify progress sum 16 and exact payload/key/coordinate equality using bounded collect (17-row limit detects extras); validate original event schema; separately compute batch Spark summaries from pilot Parquet and compare with expected counts. This is not stateful streaming aggregation, deduplication, watermark handling or checkpoint recovery. Exclusive success report `data/backend/streaming/i10_3a_spark_kafka_report.json`; raw output and checkpoints are local ignored artifacts. No final historical storage schema implied. Synthetic-only. Record versions, source hash, observed batch progress and startup/query times, not throughput claims. Syntax compilation and pure Python reference/replay verification helpers passed against synthetic fixture with identical count/coordinate shape, including missing, duplicate and wrong-key rejection. PySpark/Kafka absent in authoring environment, actual dependency resolution, streaming execution and Mac memory behavior unverified.

Commands (root):

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
.venv/bin/python -c 'import pyspark; print(pyspark.__version__)'
PYSPARK_PYTHON="$PWD/.venv/bin/python" .venv/bin/python -m src.streaming.test_i10_3a_spark_kafka
```

Expected success only after all 16 events and counts match. Next I10.3b: dedicated fresh topic and long-running micro-batch query with live arrival; I10.3c: explicit schema validation, event-ID deduplication and event-time windows. Official reference: https://spark.staged.apache.org/docs/4.1.4/streaming/structured-streaming-kafka-integration.html .

## 4.14 I10.3a — observed Spark connector results and Git checkpoint (completed)

User-supplied terminal output confirms all 16 Kafka records exactly matched the I10.2c reference by key, partition, offset and payload. Reference SHA-256 `f38719b72c31a06f2a9e9831f32e926956b311a5c0109d6181d52a05883f5643`. Spark 4.1.4, JVM connector `org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.4`, JVM Kafka client 3.9.1. Ivy resolved 11 artifacts, resolution 14683 ms, artifact download 13323 ms; retrieved 62936 kB. Native Hadoop library and adaptive-execution warnings were nonfatal. No additional Hadoop service required. Startup 30.901585625 s including resolution; stream execution 2.843768541 s. Three nonempty batches observed:

| Batch ID | Input rows | Trigger execution ms | addBatch ms | commitOffsets ms | getBatch ms | latestOffset ms | queryPlanning ms | walCommit ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 5 | 2231 | 1781 | 70 | 3 | 204 | 130 | 39 |
| 1 | 5 | 191 | 115 | 34 | 0 | 0 | 4 | 36 |
| 2 | 6 | 178 | 107 | 33 | 1 | 0 | 3 | 32 |

Partition counts 0:7, 1:6, 2:3. Types: barcode_scan 10, nova_prediction 6. Statuses: found 6, not_found 2, ambiguous 1, invalid_barcode 1, predicted 4, needs_review 1, invalid_ingredients 1. All Spark batch summaries from the saved streaming output matched the reference. Pilot output `data/backend/streaming/i10_3a_connector_5d4e38f6810e/`; success report `data/backend/streaming/i10_3a_spark_kafka_report.json`. No live arrival, checkpoint restart, deduplication or stateful aggregation yet. The very short fixed-input run is not a throughput benchmark. The larger first batch duration is consistent with startup/initial processing overhead but causes not isolated.

Git output confirms commit `8fc324c`, remote branch advanced `4a10fba..8fc324c` on `feature/bda-dl-integration`, branch tracking origin, no ahead/behind marker. Five files committed, 526 insertions and three deletions. `src/streaming/test_i10_3a_spark_kafka.py` remained untracked; stage it with this revision and push the connector checkpoint. No mobile branch changes. Prior I10.2 Git uncertainty resolved for this checkpoint by supplied output.

## 4.15 I10.3b — live micro-batches and controlled checkpoint restart (prepared)

Purpose: distinguish a bounded read of stored events from a continuously active streaming query. Use a fresh unique `food-scan-live-<suffix>` topic, three partitions, one replica, 24-hour configured retention. Never modify the verified ingestion topic. Script `src/streaming/test_i10_3b_live_stream.py` orchestrates Spark in `.venv` and invokes its own native helper through `.venv-integration/bin/python` for topic creation and publication. No new libraries, no FastAPI/model or PostgreSQL queries, no mobile changes. Stop Uvicorn to conserve RAM. Kafka stays healthy throughout; no Docker stop or deletion. Use existing Java 17, Spark 4.1.4, connector 4.1.4, local[2], 2g driver, three shuffle partitions, UTC, maxOffsetsPerTrigger=6 and two-second processing-time trigger. Use a fresh directory with raw Parquet and checkpoint; failOnDataLoss true and explicit initial zero offsets. Use strict event schema with new UUIDs per event. Native helper retries only temporary metadata/watermark reads with bounded readiness time; producer enables idempotence, acks all, verifies callback coordinates and final watermarks, no automatic application-level publication retry. Native helper subprocess timeout 100 seconds. Preserve partial topics and local files on failure.

Three waves of six synthetic fixtures, exactly two events per partition per wave. Start Spark on empty topic, wait for initial progress (120 s polling budget) before publishing wave 1; require six input rows while active. Publish wave 2 only after wave 1 processing progress; require 12 cumulative input rows in same active query. Stop query and verify exactly 12 saved records. Publish wave 3 while stopped, assert broker end offsets six per partition. Restart identical query in same Spark session using same checkpoint AND output path; require same query ID, different run ID and only six new input rows in this restarted run. Stop and verify all 18 raw records by exact key, coordinate and full validated payload, no missing or repeated coordinates. Expected partitions six each, types 12 barcode and six prediction, statuses found 6, not_found 3, ambiguous 1, invalid_barcode 1, database_unavailable 1, predicted 3, needs_review 2, invalid_ingredients 1. These status values are deliberately generated fixture outcomes, not real dependency failures or live API calls. Record phase progress and timings (producer subprocess plus polling), identities and exact counts. Polling budgets are per wait, not overall wall limits; Spark startup and individual blocking calls are separate. Exclusive success report `data/backend/streaming/i10_3b_live_stream_report.json`; per-run `wave_*.json`, `ack_*.json`, raw Parquet, checkpoint and failure evidence if needed. No deletion of topics or checkpoints.

This tests clean query stop/restart within the same Spark session, not JVM failure or a broker outage. No end-to-end exactly-once guarantee, stateful aggregation, late-event handling, event-ID deduplication or performance claim. Duplicate delivery with a new Kafka offset is not addressed yet. I10.3c will handle validation, event-time windows and deduplication. Syntax compilation and pure-Python wave verification tests passed (positive 18 records, missing/duplicate coordinate/wrong key rejection; mocked unexpected progress count rejected). PySpark and confluent-kafka unavailable in authoring environment; live execution remains pending. Official references: https://spark.apache.org/docs/4.1.2/streaming/structured-streaming-kafka-integration.html (starting offsets and checkpoint resumption); https://spark.apache.org/docs/latest/api/python/reference/pyspark.ss/api/pyspark.sql.streaming.StreamingQuery.id.html (query identity).

Commands (repo root):

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
.venv/bin/python -m src.streaming.test_i10_3b_live_stream --self-test
PYSPARK_PYTHON="$PWD/.venv/bin/python" .venv/bin/python -m src.streaming.test_i10_3b_live_stream
```

Expected final success only after verification: `SUCCESS: 12 live events and six backlog events verified; checkpoint resumed without duplicate output.`

## 4.16 I10.3b — observed live streaming and checkpoint restart (completed)

User-supplied logs show successful self-test and complete live experiment on Spark 4.1.4 with the existing Kafka connector. Fresh topic `food-scan-live-e57f8fead41f`, pilot directory `data/backend/streaming/i10_3b_live_e57f8fead41f`. Ivy reused all 11 artifacts (resolve 169 ms, artifacts 4 ms); startup 2.833330333 s. Native Hadoop, adaptive execution and job-group cancellation warnings were nonfatal in this run. The active query on the empty topic was observed before publication. All 18 exact coordinates, keys and payloads verified, six per partition. Same query ID `302d654d-df73-4ace-bd93-703202ad7c3b`, first run ID `32fb588d-6a3d-4484-80c2-4b6d097f43da`, second run ID `80358560-2fd3-44aa-b03e-b5956895b0d2`. Only six new input rows after restart; no repeated output coordinates. All three partition high watermarks advanced 2, 4, 6 with low offsets zero.

| Wave | Query during publication | Input rows | Batch ID | Trigger ms | Timing |
|---|---|---:|---:|---:|---|
| 1 | Active | 6 | 1 | 1513 | Publish to progress 3.562240542 s |
| 2 | Active | 6 | 2 | 1300 | Publish to progress 3.840631334 s |
| 3 | Stopped; then restarted | 6 | 3 | 1268 | Publish while stopped 0.725645333 s; restart to progress 1.301714791 s |

All first-run saved rows verified (12), then final 18. Status counts found 6, not_found 3, ambiguous 1, invalid_barcode 1, database_unavailable 1, predicted 3, needs_review 2, invalid_ingredients 1; 12 barcode and six prediction events. These are synthetic fixture outcomes, not actual new API requests. Progress observation includes native producer subprocess and polling. This is a same-session clean restart test, not JVM crash, broker outage, stateful deduplication or sustained throughput. Report `data/backend/streaming/i10_3b_live_stream_report.json`. I10.3a Git checkpoint was requested in revision 0.7 but no new push output supplied; last confirmed remote commit remains 8fc324c. Stage both verified Spark scripts and canonical report after checking status.

## 4.17 I10.3c1 — strict streaming validation and stateful event-ID deduplication (prepared)

Split I10.3c into two controlled substeps: c1 validates and deduplicates, c2 will test event-time windows and late arrivals. Do not combine unverified stateful operators at once. `src/streaming/test_i10_3c1_validate_dedup.py` reuses the verified I10.3b infrastructure helpers and version 1 event validator. Fresh `food-scan-live-<suffix>` topic (three partitions, one replica, 24-hour retention), no API/DB/model changes, no outage. Existing .venv Spark 4.1.4/Java17 and .venv-integration producer, local[2], 2g driver, three shuffle partitions, UTC. Native subprocess explicitly publishes synthetic raw fixtures with idempotent producer and verifies acknowledgements/coordinates and high watermarks; invalid messages intentionally bypass the ingestion route to test defense in depth. No application-level publish retry. Save synthetic fixture plan and ACKs locally. All valid events share one canonical UTC timestamp intentionally, avoiding late-arrival or watermark-expiry confounds.

| Phase | Raw deliveries | Valid deliveries | Invalid | Unique cumulative |
|---|---:|---:|---:|---:|
| Wave 1 | 9 | 6 | 3 | 6 |
| Wave 2 | 10 | 7 | 3 | 10 |
| Total | 19 | 13 | 6 | 10 |

Wave 2 repeats three exact event IDs/payloads from wave 1 at new Kafka offsets and introduces four new events. Distinct scans of the same barcode retain separate IDs. Final partition counts planned 7/6/6. Invalid reasons: malformed JSON and invalid UTF-8 (2 invalid_json); wrong GTIN checksum, unknown field and invalid predicted NOVA (3 invalid_schema); one mismatched message key. Python UDF on Kafka binary key/value uses strict UTF-8/JSON, rejects duplicate JSON keys, nonstandard constants, null or >8192-byte payloads, calls the existing strict schema validator, and checks key equals event ID. Invalid payload contents are not retained in validation output; retain only Kafka topic/partition/offset and reason. Synthetic fixture plans deliberately contain raw test bytes locally; never use this helper to ingest real user data. Valid rows retain canonical JSON, event ID and timestamp. No SQL permissive parsing substitutes for strict schema rules. UDF is a correctness-first prototype, not performance optimized.

Two separate checkpointed AvailableNow streaming queries per wave: Kafka -> validation Parquet decisions; then streaming read of the decision files -> valid filter -> timestamp parsing -> withWatermark(event_ts, '2 minutes') -> dropDuplicatesWithinWatermark(['event_id']) -> deduplicated Parquet. Persist checkpoints and output paths for both across waves. Query IDs must remain the same per stage, run IDs change. Verify every coordinate, reason, canonical payload, ID and timestamp in validation output; exact unique ID/payload map and parsed timestamps in deduplicated output. Assert validation raw source counts, record dedup source metrics without strict raw count assumption because filter pushdown can affect scan metrics. Record state operator progress where available. Final expected 19 raw, six invalid, three duplicate deliveries removed, ten unique; wave 1 six unique, wave 2 ten cumulative. This isolates state recovery from late arrivals and does not prove permanent deduplication or conflicting-payload handling. Two-minute watermark is an engineering pilot threshold, not measured delay policy; state eviction/late handling will be exercised separately. No final historical storage contract, SQL analytics, mobile or production exactly-once guarantee. Refuse prior success report overwrite; preserve partial directories and topics. Output `data/backend/streaming/i10_3c1_validate_dedup_report.json`; pilot `i10_3c1_validate_dedup_<suffix>` with validated/deduplicated data and separate checkpoints. Python syntax and pure Python 19-record fixture/validation/dedup verification self-tests passed, including missing/duplicate/wrong-reason and size/duplicate-field guards. Spark and Kafka unavailable in author environment; live UDF, file source/sink and state store execution pending.

Commands from repository root:

```bash
.venv/bin/python -m src.streaming.test_i10_3c1_validate_dedup --self-test
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
PYSPARK_PYTHON="$PWD/.venv/bin/python" .venv/bin/python -m src.streaming.test_i10_3c1_validate_dedup
```

Official Spark 4.1.4 deduplication API: https://spark.apache.org/docs/4.1.4/api/python/reference/pyspark.sql/api/pyspark.sql.DataFrame.dropDuplicatesWithinWatermark.html . It requires an event-time watermark; too-late data can be dropped and deduplication is bounded, not permanent. Next I10.3c2: event-time windows, delayed events and controlled watermark advance, followed by final storage design.

## 4.18 I10.3c1 — observed streaming validation and deduplication results (29 November 2026)

User supplied successful self-test and live execution. Spark 4.1.4, connector `org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.4`, all 11 Ivy artifacts reused (resolve 180 ms, artifacts 3 ms). Topic `food-scan-live-0b013228a0b9`; pilot `data/backend/streaming/i10_3c1_validate_dedup_0b013228a0b9`. Both validation and deduplication query IDs persisted across runs, with changed run IDs. Exact fixture verification passed. Final raw records 19, valid deliveries 13, invalid JSON/encoding 2, invalid schema 3, key mismatch 1; six total rejected. Three duplicate deliveries removed, ten unique valid events, no rows dropped by watermark. Final partition high offsets 7/6/6, lows zero. Final reconciliation 19 = 6 rejected + 3 duplicate + 10 unique.

| Wave | Raw input | Cumulative valid / invalid | Cumulative unique | Validation trigger ms | Dedup data trigger ms | State rows / newly updated / duplicates dropped |
|---|---:|---|---:|---:|---:|---|
| 1 | 9 | 6 / 3 | 6 | 2727 | 544 | 6 / 6 / 0 |
| 2 | 10 | 13 / 6 | 10 | 1282 | 317 | 10 / 4 / 3 |

Wave 1 additional zero-input dedup trigger took 229 ms. All valid event times `2026-11-29T08:41:21.585Z`, advanced watermark `2026-11-29T08:39:21.585Z`; initial watermark epoch. No state rows removed and no watermark drops. Three state stores/shuffle partitions. Operator `dedupeWithinWatermark` custom metric `numDroppedDuplicateRows=3` in wave 2; confirms stateful repeat suppression rather than output-only count. State memoryUsedBytes 2176 (wave 1 data), 3032 (wave 1 empty), 3856 (wave 2 data); not total JVM/process memory. Validation query ID `60c35890-f19a-4c65-9b24-0c71dc2e566a`; dedup query ID `674b1016-c603-4af7-bfad-2fbc24d7d9e1`. Native-library/AQE warnings nonfatal. HDFSBackedStateStoreProvider reported reading prior state snapshots/deltas on restart; missing checksum files mean checksum verification was unavailable for those named snapshots, not proof of corruption or exhaustive integrity verification. Exact output passed. Report `data/backend/streaming/i10_3c1_validate_dedup_report.json` (local). No production exactly-once guarantee, conflicting IDs, watermark expiry or actual mobile lateness evidence. Previous Spark Git checkpoint still unconfirmed; last observed remote commit 8fc324c. Stage verified c1 script and earlier verified Spark scripts/report as needed.

## 4.19 I10.3c2 — event-time windows and controlled late arrivals (prepared)

Purpose: prove that Spark counts events by the time they occurred, not the time they arrived, and finalizes old windows under a watermark. Isolate the aggregation operator from the already verified Kafka/validation/deduplication stages using a fresh **prevalidated synthetic JSON file stream**, rather than publishing to Kafka again. Four atomic file arrivals in distinct AvailableNow runs with one preserved checkpoint and append-only Parquet sink. No new packages or Kafka connector download needed. Use Spark 4.1.4, Java17, .venv, local[2], driver 2g, shuffle partitions 3, UTC, no-data micro-batches enabled. Input fixtures reuse v1 schema validator and distinct UUIDs; anchor T is current UTC minute floor minus ten minutes, all times in the past. Input files contain synthetic payloads only. Group by one-minute tumbling event-time window, origin, event_type, status; count rows. Two-minute watermark delay is a pilot assumption, not a measured mobile lateness distribution. Append mode only emits windows when finalized; no interim dashboard values. Output fields window_start_epoch/window_end_epoch (UTC epoch seconds), origin, event_type, status, event_count. Each wave added atomically outside source dir then renamed; retain previous files/checkpoint. No deletion or change to previous pilot or serving API.

| Wave | New event times relative to T (s) | Watermark after processing (s) | Cumulative finalized event count | Late drops in wave | Remaining aggregate state rows |
|---|---|---:|---:|---:|---:|
| 1 | 10 found, 20 found, 70 predicted | -50 | 0 | 0 | 2 |
| 2 | 40 found (out of order), 245 not_found | 125 | 4 | 0 | 1 |
| 3 | 30 ambiguous (too late), 190 predicted (out of order) | 125 | 4 | 1 | 2 |
| 4 | 425 needs_review | 305 | 6 | 0 | 1 |

Expected exact finalized groups (relative minute offsets): [0,1) barcode_scan/found count3; [1,2) nova_prediction/predicted count1; [3,4) nova_prediction/predicted count1; [4,5) barcode_scan/not_found count1. All origin synthetic. Event +425 belongs to minute [7,8), intentionally open; one too-late event discarded. Eight input = six finalized + one too late + one pending. Pending is not lost. New maximum observed timestamp moves watermark, not wall clock; late event at +30 has window end +60 behind prior watermark +125. +40 and +190 should be counted since their windows were not closed. No universal guarantee of dropping every event past delay; this test specifically checks closed-window behavior. Assert exact output each wave, source count, expected watermark, state-store row counts and drop/removal metrics (four removed aggregate groups, one late row), stable query ID and distinct run IDs. Keep full progress in phase reports. Self-test independent simple reference and negative missing/duplicate/wrong-count verification; syntax and pure Python self-test passed locally, PySpark unavailable here so live results unverified. In particular exact watermark/metrics depend on Spark execution and are intentional assertions, not claimed measurements. Failure writes partial evidence in isolated pilot; do not overwrite successful reports. Output `data/backend/streaming/i10_3c2_event_windows_report.json`, pilot `i10_3c2_event_windows_<suffix>` with input, finalized Parquet and checkpoint. Next I10.4: connect validated/deduplicated stream to durable storage and analytics, distinguish finalized vs provisional windows and keep late-event policy explicit. No mobile or production-scale claim.

```bash
.venv/bin/python -m src.streaming.test_i10_3c2_event_windows --self-test
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
PYSPARK_PYTHON="$PWD/.venv/bin/python" .venv/bin/python -m src.streaming.test_i10_3c2_event_windows
```

Official references: https://spark.apache.org/docs/4.1.0/streaming/apis-on-dataframes-and-datasets.html (window aggregation, append mode and AvailableNow), https://spark.apache.org/docs/4.1.4/api/scala/org/apache/spark/sql/Dataset.html (watermark semantics).

## 4.20 I10.3c2 — first execution stopped at JSON progress serialization (observed); correction prepared

User supplied the terminal traceback. The original eight-event reference self-test passed separately and again during execution. Pilot directory `data/backend/streaming/i10_3c2_event_windows_5741b4693c97`; anchor UTC `2026-11-29T08:39:00.000Z`. Spark started with nonfatal native Hadoop and AQE warnings. Wave 1 reached line 147 (`write_json(..., entry)`) after query termination, input-count check, state-metric presence, expected watermark and exact finalized-row assertions. Raw `query.recentProgress` was embedded in the phase entry; Python `json.dump` raised `TypeError: Object of type UUID is not JSON serializable`. Spark progress objects can store UUIDs internally although indexed access returns string IDs (see PySpark listener implementation: https://spark.apache.org/docs/4.0.0/api/python/_modules/pyspark/sql/streaming/listener.html). Exception handling attempted to serialize the same phase entry and failed again, masking the original exception with a secondary report-writing traceback. The first-wave late-drop and remaining-state assertions after the failed write were not reached; no complete I10.3c2 result is claimed. No final success report was shown. Preserve the failed pilot directory; the phase/failure JSON may be incomplete. No Kafka/serving/database changes. Prior results remain intact.

Correction distributed as `test_i10_3c2_event_windows_v2.py`, installed under the original module name. Normalize Spark progress recursively at the report boundary via a JSON round trip with an explicit UUID-to-string encoder; reject unknown non-JSON types rather than silently stringifying numerical metrics or arbitrary objects. The same normalized phase data feeds phase/failure/final reports. Failure report exceptions now produce a warning and re-raise the original exception. All input fixtures, window/watermark settings, output sink, checkpoint design and assertions remain unchanged. Regression self-test reproduces the Spark-style dict subclass with indexed string access but raw UUID storage, confirms ordinary json.dumps fails, then checks exact normalized metrics and round trips of phase, failure and final reports using the existing writer. Unknown object rejection tested. Syntax and original plus new self-tests passed locally; PySpark unavailable in author environment so actual Spark execution remains unverified. Re-run the original module with a fresh uniquely named pilot directory; do not resume or delete the failed pilot and do not remove any existing success report. No Git checkpoint for this unverified correction until live success. Last confirmed remote commit remains 8fc324c unless newer evidence is provided.

## 4.21 I10.3c2 — corrected event-time window experiment (observed complete)

The user's supplied terminal report confirms both self-tests, all four waves, and final `passed: true`. Spark 4.1.4; anchor UTC 2026-11-29T08:42:00.000Z; source prevalidated synthetic JSON file stream. Output directory `data/backend/streaming/i10_3c2_event_windows_73d41e241ffe`; report `data/backend/streaming/i10_3c2_event_windows_report.json`. The earlier failed directory is preserved. Stable query ID `5d83c794-e274-4769-a93e-48f14388033a` and four distinct run IDs. Window 1 minute, watermark delay 2 minutes, append-mode Parquet. The UUID correction worked for real Spark progress reporting; no changes to aggregation algorithm.

| Wave | Inputs | Watermark UTC | Cumulative finalized events | Late drops | State groups removed | State groups remaining | Elapsed seconds |
|---|---:|---|---:|---:|---:|---:|---:|
| 1 | 3 | 08:41:10 | 0 | 0 | 0 | 2 | 1.866550 |
| 2 | 2 | 08:44:05 | 4 | 0 | 2 | 1 | 0.691318 |
| 3 | 2 | 08:44:05 | 4 | 1 | 0 | 2 | 0.332351 |
| 4 | 1 | 08:47:05 | 6 | 0 | 2 | 1 | 0.596269 |

Exact finalized groups (all synthetic): [08:42,08:43) barcode_scan/found 3; [08:43,08:44) nova_prediction/predicted 1; [08:45,08:46) nova_prediction/predicted 1; [08:46,08:47) barcode_scan/not_found 1. Eight inputs = six finalized + one dropped as too late + one pending (08:49 minute). Four aggregate state groups removed. Two delayed-but-eligible events counted; one older event in finalized window dropped. Checkpoint reload/AQE/native Hadoop warnings did not prevent assertions; missing snapshot checksums mean checksum verification was unavailable for named files. No claim of exhaustive checkpoint integrity. Wave elapsed times include bounded query operation, not individual event latency or sustained throughput. All timestamps are synthetic, not real mobile activity. Isolated file stream; no live Kafka or API in this experiment. User copied revision 0.10 to canonical report, but no new Git push supplied (last confirmed 8fc324c). I10.3 complete at pilot scope.

## 4.22 I10.4a — integrated historical analytics pipeline (prepared)

Purpose: combine verified Kafka validation, stateful deduplication, typed historical Parquet and finalized minute windows in one executable pilot. Reuse the existing strict `classify` and `verify_validation` helpers, native topic creation and publisher from I10.3b/c1, and the original synthetic v1 contract. Do not consume old experiment topics (24-hour retention); create a fresh three-partition `food-scan-live-<suffix>` topic and isolated `data/backend/streaming/i10_4a_history_<suffix>` directory. No API, PostgreSQL, model or mobile changes. No new dependencies. Java 17, Spark 4.1.4, local[2], 2g driver, three shuffle partitions, UTC and existing Kafka connector. Native producer subprocess uses .venv-integration; Spark runs in .venv.

`test_i10_4a_historical_pipeline.py` provides a reusable `process_cycle` stage function driven by a controlled test. Each cycle drains three independently checkpointed AvailableNow queries sequentially, not an unattended continuous service. Stage 1 writes `validated` Parquet with topic/partition/offset, reason and canonical payload only for valid records. Invalid records retain coordinates/reason, not payload. Stage 2 reads those decisions, strictly validated v1 payloads parsed into typed fields (integer schema version and nullable NOVA groups, string identifiers/status/source, timestamp event_ts), filters valid rows and deduplicates event_id using two-minute watermark. `history` Parquet retains typed event fields plus source coordinates. Stage 3 reads history and writes `finalized` Parquet (one-minute window start/end UTC epoch seconds, origin, event_type, status, event_count), append-only when closed by two-minute watermark. Each sink has its own checkpoint. Historical rows represent events admitted by bounded deduplication, not an immutable full raw archive; excessively late events may be withheld. No global ID uniqueness or conflict resolution after state expiry; future work required. No compaction or storage retention yet. No synthetic-to-real event conflation.

Controlled fixture design: first two waves reuse I10.3c1 19-record plan (13 valid deliveries, six invalid, three exact repeats, ten unique). Set valid timestamps to anchor UTC minute floor minus ten minutes +10s. Third wave nine new unique valid events at anchor +5m05s advances event time without using future timestamps. Publish once via existing native helper, verify explicit partition offsets and acknowledgements. Fourth cycle has no publication. Verify each validation coordinate/reason/payload, each historical event field/timestamp/allowed source coordinate, exact window counts, same query IDs/new run IDs, duplicate metric and no late drops expected in ordered pilot. No-input cycle must not add records. Full expected cumulative counts:

| Cycle | New Kafka deliveries | Received cumulative | Valid deliveries cumulative | Invalid cumulative | Historical unique | Finalized events | Pending events |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 9 | 9 | 6 | 3 | 6 | 0 | 6 |
| 2 | 10 | 19 | 13 | 6 | 10 | 0 | 10 |
| 3 | 9 | 28 | 22 | 6 | 19 | 10 | 9 |
| 4 | 0 | 28 | 22 | 6 | 19 | 10 | 9 |

First ten unique events should form six exact finalized groups in the first minute: barcode_scan/found 3, not_found 2, ambiguous 1, invalid_barcode 1, database_unavailable 1; nova_prediction/predicted 2. Nine latest events remain open. Final 28 = 6 invalid + 3 duplicate deliveries + 19 historical; 19 historical = 10 finalized + 9 pending. Count history and finalized windows separately (do not add them as independent events). Final report `data/backend/streaming/i10_4a_historical_pipeline_report.json` plus per-cycle phase, ack and fixture files. Printed summary omits detailed phases, saved report retains them. Fresh isolated pilot directory on failure; no auto retry of publishing and no overwrite of successful report. Syntax compilation and pure Python fixture/negative verification self-tests passed in report-author environment; live PySpark/Kafka execution unavailable and remains unverified. Reusing verified code reduces but does not eliminate integration risk. No production service, continuous multi-stage operation, PostgreSQL sink, dashboard or load claims. Next verify the integrated pilot, then provision isolated PostgreSQL analytics schema and idempotent ingestion with read-only dashboard access.

```bash
.venv/bin/python -m src.streaming.test_i10_4a_historical_pipeline --self-test
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
PYSPARK_PYTHON="$PWD/.venv/bin/python" .venv/bin/python -m src.streaming.test_i10_4a_historical_pipeline
```

## 4.23 I10.4a — observed integrated historical pipeline results

User supplied the complete terminal summary for the successful I10.4a run on 29 November 2026. Spark 4.1.4, connector `org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.4`; fresh topic `food-scan-live-ba7bc5364030`, run `data/backend/streaming/i10_4a_history_ba7bc5364030`, anchor 2026-11-29T09:41:00.000Z. Self-test and all four processing cycles passed. Observed cumulative delivery/history/finalized/pending counts: 9/6/0/6, 19/10/0/10, 28/19/10/9, 28/19/10/9. Final validation: 22 valid deliveries, two invalid JSON/encoding, three invalid schema, one key mismatch. Three duplicate deliveries removed; 19 unique typed historical events, six finalized minute groups covering ten events, nine events pending. No intended late drops in this pilot; the script asserts none. Empty-input rerun unchanged. History by type: 16 barcode_scan, three nova_prediction. Status totals: found 6, not_found 4, ambiguous 2, invalid_barcode 2, database_unavailable 2, predicted 3. These are synthetic status fixtures, not observed database failures or actual inference traffic. The exact finalized groups are checked against fixture plan as described in 4.22; the console summary omits row-level groups and detailed per-cycle timing. Saved report is `data/backend/streaming/i10_4a_historical_pipeline_report.json`. The assistant has the supplied console output, not the live Parquet or complete local report. Native Hadoop, hostname fallback, AQE and state-store reload/missing checksum warnings were nonfatal; no exhaustive checkpoint integrity claim. Set `SPARK_LOCAL_IP=127.0.0.1` for the next local-only Spark read to avoid unnecessary interface binding. No new performance claim, continuous unattended service or PostgreSQL publication yet. Latest confirmed streaming commit remains 8fc324c; subsequent push not supplied.

## 4.24 I10.4b — PostgreSQL analytics snapshot (prepared)

Purpose: serve fast dashboard queries without launching Spark on each refresh. This is a bounded materialization pilot from the verified historical run, not a live JDBC/foreachBatch sink. Two explicit stages in `src/streaming/test_i10_4b_analytics_storage.py`: `.venv` with existing Java 17 and Spark reads the three committed Parquet datasets from the successful I10.4a report, verifies all 28 validation decisions and exact source coordinates/payloads against saved wave files, all 19 historical records and timestamps, six exact finalized groups, status/type counts and source digest. Collect is deliberately bounded to the known tiny pilot (29/20/7 row guards); the driver computes supplementary counts with Python Counter, not a new distributed aggregation benchmark. Finalized minute counts are the actual Spark output. Export canonical JSON snapshot and SHA-256 to `data/backend/streaming/i10_4b_analytics_snapshot.json`. Reuse identical export only; stop if it differs. Source report SHA-256 identifies local evidence, not cryptographic proof of origin. No Kafka reread, so expiry of the original topic does not prevent this test. No new dependency.

Separate `analytics` schema, with five tables: `pipeline_runs` (run ID primary key, topic, source and snapshot digests, reconciled delivery/history/finalized/pending counters); `status_counts` (run/origin/event_type/status, counts across all admitted history); `nova_counts` (run/origin/label_source/nova_group, counts for found products and successful predictions separately; group 0 is missing recorded label, not a NOVA class); `product_counts` (run/origin/GTIN-14, counts of found scans only, not all lookup attempts or unique consumers); `minute_counts` (run/window_start_epoch/window_end_epoch/origin/event_type/status, finalized groups only; UTC epoch seconds). Composite keys include run ID; all count rows positive, metadata reconciles and all rows checked before commit. Do not sum finalized counts on top of history totals. No actual consumer data; all origin synthetic. Nine pending historical events remain included in historical status counts, not in finalized minute counts.

Native `.venv-integration` uses existing Psycopg and local `food_admin` password from ignored `infra/.env` via the existing password reader; no printing credentials. Administrator used only for this local provisioning and bounded snapshot publication, not for serving the dashboard. All DDL and publication confined to `analytics`; transaction-scoped advisory lock coordinates cooperating publishers. Create tables if absent, insert immutable snapshot only if run ID absent, compare digest and every stored row for an existing run, refuse conflicting data rather than overwrite. Verify exact readback before commit. In a second separate transaction rerun publication, require no second insertion and exact same rows; then read back once more with a fresh connection. Verify two fixed catalogue keys (one singleton and one ambiguous) and projected fields before/after; no full catalogue integrity claim. No destructive DDL, no database restart, no modification to existing role or API. Publish only with healthy PostgreSQL. Raw report `data/backend/streaming/i10_4b_analytics_storage_report.json`. If first commit succeeds but reporting fails, identical snapshot can be checked again (unless a completed report exists); preserve any partial files and inspect. No concurrent writer/load/crash tests or permanent global event-ID guarantee. Existing arbitrary incompatible analytics tables may fail the transaction; no automatic migration. A dedicated read-only analytics role is required for I10.5 before dashboard use; a restricted writer and incremental refresh orchestration remain future work.

Commands from root:

```bash
.venv/bin/python -m src.streaming.test_i10_4b_analytics_storage --self-test
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
SPARK_LOCAL_IP=127.0.0.1 PYSPARK_PYTHON="$PWD/.venv/bin/python" .venv/bin/python -m src.streaming.test_i10_4b_analytics_storage --export
.venv-integration/bin/python -m src.streaming.test_i10_4b_analytics_storage --publish
```

Python syntax and isolated pure Python self-test passed: fixture aggregation, counts by label source, product totals, sorted unique keys, digest JSON round trip, four negative checks (missing event, missing finalized group, duplicate ID, inflated status count). PySpark, Psycopg and live PostgreSQL unavailable in report-author environment; export and SQL transactions require Mac verification. No actual database row counts, publication durations or dashboard access claimed. Next I10.5 read-only analytics access and dashboard, followed by reusable incremental/continuous pipeline and benchmarks.

## 4.25 I10.4b — observed PostgreSQL analytics publication

User supplied complete console results on 29 November 2026. Pure self-test, Spark export, PostgreSQL exact readback, second transaction and catalogue fixture comparison all passed. Verified 28 validation decisions, 19 historical events and six finalized groups. PostgreSQL 17 container healthy. Run `i10_4a_history_ba7bc5364030`, topic `food-scan-live-ba7bc5364030`. Source report SHA-256 `da3131b2a717934c055f0d334408b83838cf4460b0f164c74ba896e0020ed169`; snapshot SHA-256 `1c688c609f7f9c11c466f1a2e78ad07238f24e5a68d9627a070074a3d962bca6`. First publication inserted one snapshot; repeat unchanged. First transaction 0.026083415999892168 s; repeat 0.007772041994030587 s (connection, transaction and checks included as implemented; not sustained throughput). Manual psql confirmed all five analytics tables owned by food_admin, and one run metadata row.

| Table | Stored rows |
|---|---:|
| pipeline_runs | 1 |
| status_counts | 6 |
| nova_counts | 4 |
| product_counts | 2 |
| minute_counts | 6 |

Received 28, rejected 6, duplicates 3, historical 19, finalized 10, pending 9. Status counts: barcode_scan ambiguous 2, database_unavailable 2, found 6, invalid_barcode 2, not_found 4; nova_prediction predicted 3. NOVA recorded missing (0) 2, group 1 4; predicted group 1 2, group 4 1. Found GTIN-14 `00000105000011` 4, `00000105000059` 2. All six finalized groups share the UTC window 09:41–09:42 on 2026-11-29 (epoch 1795945260–1795945320): barcode ambiguous 1, database_unavailable 1, found 3, invalid_barcode 1, not_found 2; predicted 2. These are synthetic outcome fixtures, not observed outages or model inference measurements. No changes to catalogue fixtures observed. Data only from supplied logs, not direct database access. Report `data/backend/streaming/i10_4b_analytics_storage_report.json`; snapshot `data/backend/streaming/i10_4b_analytics_snapshot.json`. Latest confirmed remote commit remains 8fc324c; subsequent pushes not supplied.

## 4.26 I10.5 — read-only analytics reader and Streamlit dashboard (prepared)

I10.5a: `src/streaming/analytics_db_access.py` provisions separate LOGIN `food_analytics_reader`, no superuser/createdb/createrole/inherit/replication/bypassrls, connection limit 5, default read-only, statement timeout 10 seconds. Existing administrator used solely for this initial provisioning, using ignored local `infra/.env`. SCRAM verifier, new random 48-hex secret in exclusive owner-only `infra/.env.analytics` (0600); stop if path tracked or not ignored, or file/role already exists. No credential output or automatic reset. Explicit CONNECT, USAGE analytics, SELECT only on five analytics tables. No catalogue grants. Verify role attributes, direct memberships, read-only default, schema rights, table and column privileges on five analytics and three existing catalogue tables. Resolve table OIDs via pg_class/pg_namespace to avoid relying on access to catalogue namespace. Attempt zero-row UPDATE under explicit read-write transaction and expect InsufficientPrivilege; rollback regardless. Verify exact snapshot against existing export and successful report plus digest. Verification report `data/backend/streaming/i10_5a_reader_report.json`. Repeated verification preserves prior report and prints new results. Privilege tests scoped to these tables, not a cluster-wide security audit; reader uses local loopback.

I10.5b: `src/streaming/analytics_dashboard.py` connects exclusively via reader; no administrator, Spark or DL at runtime. Read selected run from five tables in repeatable-read read-only transaction; reconstruct sorted canonical snapshot, validate totals/keys and SHA-256 before rendering. Snapshot selector and manual refresh (no caching); synthetic origin only, historical counts distinct from finalized minute counts; separate recorded/predicted NOVA and missing bucket; GTIN strings and found-only rankings; UTC minute chart, provenance, graceful database failure message. Dashboard does not enrich names from catalogue; user can see GTINs. Immutable snapshots are not real-time refresh; later orchestration must publish new run snapshots or implement an explicit incremental contract. No automatic telemetry or real-user statistics. Local Streamlit server bound 127.0.0.1:8501; disable usage telemetry; no public exposure. New isolated `.venv-dashboard` built with existing Python 3.12; `requirements-dashboard.txt` pins Streamlit 1.67.0 and psycopg[binary] 3.3.9; transitive dependencies not locked. Add exact secret and environment paths to .gitignore before provisioning. No modifications to existing Spark/model environments.

`src/streaming/test_i10_5_dashboard.py` pure self-test reconstructs supplied snapshot and verifies exact supplied digest, KPIs 16/3/6/3, recorded/predicted distributions, GTIN strings and 09:41 UTC totals 8 scans/2 predictions; mock readback rejects corrupt digest, inflated counts and missing window. `--live` additionally runs role verification and compares current DB snapshot. Python syntax checks and pure tests passed in author environment. Psycopg/Streamlit and live PostgreSQL unavailable there; installation, real SQL privilege assertions and browser rendering still pending on Mac. No fabricated dashboard screenshot. Next verify live reader and browser, then implement reusable incremental/continuous pipeline and measured performance tests.

## 4.27 I10.5 — observed reader and dashboard results, UI revision 2

User supplied console logs: `food_analytics_reader` provisioned, all five analytics tables verified, three catalogue tables denied, UPDATE denied, default read-only true and exact snapshot digest `1c688c609f7f9c11c466f1a2e78ad07238f24e5a68d9627a070074a3d962bca6` verified. Reverification at 2026-11-29T10:16:03.409936+00:00 passed. Installed Streamlit 1.67.0, Psycopg 3.3.9, Altair 6.3.0, pandas 3.1.1, PyArrow 26.0.1 in isolated dashboard environment; pip check passed. Pure and live dashboard checks passed. Streamlit server launched on 127.0.0.1:8501 and supplied screenshot showed correct KPIs 28/19/16/3/6/3/6/3 and outcome counts. User found original layout crowded; screenshot displayed a connecting indicator, not evidence of continuous updates. Server subsequently stopped by user. Git push `1b054ae..a77dd62` verified for I10.4a/b; dashboard files remained untracked at that checkpoint.

UI revision 2 replaces only `analytics_dashboard.py`: navy panels, compact responsive KPI grid, clearly labelled reconciliation, sorted horizontal bars with full outcome names and count labels, prediction-success ring with denominator, separate navigation for NOVA, GTIN rankings, finalized windows and pipeline provenance. Detailed tables collapsed on Overview. Keeps exact existing `dashboard_data` and restricted reader connection, verification and snapshot selection. No new dependency or credential change. Uses explicit published-snapshot/synthetic labels (not Live or model accuracy), manual refresh and UTC. A visual mockup was generated in earlier conversation, not a screenshot of the redesigned implementation. New UI syntax, old exact snapshot regression tests and markup checks for supplied counts and zero-denominator cases passed; real browser rendering still requires verification. Native Streamlit/Psycopg not available in author environment.

## 4.28 I10.6a — incremental snapshot publication pilot (prepared)

`test_i10_6a_incremental_snapshots.py` reuses verified I10.4a three-stage checkpointed AvailableNow pipeline on a fresh synthetic topic and uses I10.4b atomic immutable publication. Small backward-compatible identity extension in `test_i10_4b_analytics_storage.py` accepts `i10_6_stream_<12 lowercase hex>_r<6 decimal digits>` with positive revision and matching `food-scan-live-<12 hex>` topic; old I10.4a identities and fingerprint validation preserved. No schema migration. Cumulative reference records are independently reconciled against exact validation decisions, typed history and finalized windows. Source digest for new revisions is canonical JSON digest of cumulative synthetic fixture records (unlike old snapshot, which hashes the source experiment report). Separate publisher subprocess runs with existing integration environment and local administrator; readback via restricted reader. Snapshots immutable and not additive across revisions. No automatic retries on uncertain publication. Empty-input fourth cycle reuses revision 3 and must not insert another snapshot. Previous revisions reverified via idempotent publication and reader readback. Existing pilot history and backend unaffected.

| Cycle | New deliveries | Cumulative history | Finalized | Expected DB insert |
|---|---:|---:|---:|---|
| 1 | 9 | 6 | 0 | Revision 1 |
| 2 | 10 | 10 | 0 | Revision 2 |
| 3 | 9 | 19 | 10 | Revision 3 |
| 4 | 0 | 19 | 10 | None |

Pure self-tests for three cumulative snapshots, unchanged fourth revision, old and invalid identities passed; existing I10.4b and I10.5 tests passed with compatibility change. All changed files syntax checked. Actual Spark/Kafka/PostgreSQL run unverified; no new results claimed. Report `data/backend/streaming/i10_6a_incremental_snapshots_report.json`; fresh uniquely named evidence directory and topic. Bounded full-history readback only; not an unattended continuously running service or a scalable incremental aggregate sink, no new API/mobile traffic, no end-to-end exactly-once claim. Next validate three revisions in dashboard, then implement ongoing orchestration/restricted writer and benchmark scaled workload, lag, recovery and resource usage. Keep Android branch separate.

## 4.29 I10.6a — observed incremental publication and dashboard UI revision 3

User logs confirm the redesigned Streamlit app launched locally and reader verification passed again at 2026-11-29T10:29:01.859255+00:00. Screenshot shows the correct overview KPIs and charts, but the eyebrow text overlaps the fixed native Streamlit toolbar. The previous custom `.block-container` top padding was 2.3rem; revision 3 increases it to 4.75rem (76 CSS pixels at a 16px root) and also targets `stMainBlockContainer`, preserving native toolbar controls. Four deprecated `use_container_width=True` arguments changed to `width='stretch'`, as recommended by the installed Streamlit runtime. No database, query, chart calculations, navigation, schema or credential change. Syntax and original pure dashboard regression checks passed; corrected browser layout not yet verified on Mac. The connecting indicator in the screenshot is not evidence of a database fault or live data updates.

I10.6a passed on topic `food-scan-live-85ef7e2fd81b`, output `data/backend/streaming/i10_6a_incremental_85ef7e2fd81b`. Three cumulative immutable snapshots (`i10_6_stream_85ef7e2fd81b_r000001` through `r000003`) were published, reader exact match passed on all four cycles, prior revisions remained unchanged, no-input repeat inserted nothing. All three stage query IDs persisted, run IDs changed. No watermark drops; three duplicates removed during cycle 2. Observed durations:

| Cycle | New deliveries | Historical | Finalized | Pending | Inserted | Cycle seconds | Publication seconds |
|---:|---:|---:|---:|---:|---|---:|---:|
| 1 | 9 | 6 | 0 | 6 | yes | 6.527123041 | 0.041222333 |
| 2 | 10 | 10 | 0 | 10 | yes | 3.164953500 | 0.035315417 |
| 3 | 9 | 19 | 10 | 9 | yes | 3.578824500 | 0.028938459 |
| 4 | 0 | 19 | 10 | 9 | no | 0.379031208 | 0.030803875 |

Snapshot digests respectively `9c2b86666b85aa5cf012d8936c876201c650e268b4b15f2d5647b7776d65e8ad`, `3785ad05ebd00c9a3735bb30a05e86d6ae8b571c05b97d8c06f3a6a03286ac3a`, `da38d7725ca7864eaea80cd1de2c897162463cfdd7461363f94e7f2f66f77f53`; fourth equals third. Final reconciliation 28 = 19 historical + 6 rejected + 3 duplicates. These tiny controlled synthetic cycles are not a throughput benchmark or an unattended service; full bounded history readback, local administrator publisher, watermark-bounded deduplication and missing checkpoint checksum caveats remain. Actual browser selection of all new revisions not yet supplied. Latest confirmed Git push a77dd62; dashboard/incremental commit pending. Next verify header and revision selector, commit, then proceed to reusable orchestration and scaled performance/recovery tests.

## 4.30 I10.5 closeout and I10.6b.1 — orchestration preflight (29 November 2026)

Latest terminal paste confirms the v3 dashboard was copied into `src/streaming/analytics_dashboard.py`, Streamlit launched on loopback port 8501 and was stopped manually with Ctrl+C. Report v0.15 was copied to the canonical docs path. User explicitly confirms the corrected dashboard looks good. Individual browser selections of the three incremental revisions have not been separately evidenced. Latest independently supplied remote checkpoint remains a77dd62; current branch status and later push need verification. No additional streaming experiment was performed in this turn.

Next I10.6b: extract a reusable bounded, checkpoint-aware orchestration path from the verified I10.6a pilot; keep existing tests and dashboard unchanged. First inspect exact current source for `process_cycle`, snapshot building/identity checks, publication transactions, role access, and reader selection. Separate deterministic fixture generation and assertions from execution. Plan persistent topic/checkpoint/run identity, bounded serial AvailableNow cycles, exclusive process ownership, no new snapshot on unchanged committed input, explicit recovery after uncertain publication, and a restricted analytics writer (not catalogue administrator). Do not adopt a polling or publication interval until tested; no automatic HTTP event retries, live Android ingestion, or production guarantees. Existing single broker and watermark limitations remain. Subsequent proposed subdivisions: I10.6c controlled scale/lag/latency benchmarks and I10.6d recovery/fault tests. No new runtime code, credentials, schema or dependency changes yet.

Preflight: verify the integration branch, inspect Git changes, check that local data, environments and credentials remain ignored/untracked, stage only reviewed streaming source, requirements, ignore rules and report, then record the checkpoint. Obtain the current source files (not data, secrets, or trained models) before refactoring; report descriptions alone do not establish exact Python function signatures or environment keys. The orchestration implementation and its tests remain pending.

## 4.31 I10.6b — restricted writer and reusable bounded worker (prepared, 29 November 2026)

Git evidence: user terminal confirms integration commit `ff0ab42` pushed from `a77dd62`, local HEAD and origin synchronized, clean status. Seven staged files, 573 insertions and 6 deletions. Both original local secrets and generated data/environments ignored, original secrets untracked. Source ZIP supplied and inspected; exact existing `process_cycle`, strict validator, history/window verification, `build_snapshot`, `readback` and reader helpers reused. Existing dashboard and test files unchanged.

New files `src/streaming/analytics_db_writer.py` and `src/streaming/streaming_worker.py`. Writer provisioned once using administrator, random SCRAM credential in ignored mode-0600 `infra/.env.analytics-writer`; SELECT/INSERT only on five existing analytics tables, no DDL or catalogue grants. Verify role attributes, membership, schema rights and table/column privileges for five analytics and three catalogue tables, rollback zero-row UPDATE/DELETE denial tests. Publisher uses same advisory transaction lock and snapshot readback, inserts only when revision absent, refuses digest conflict and confirms exact readback via independent reader. Scope is named relations, not cluster-wide security audit; a trusted writer can still insert data, so local worker validation is required. No new dependency or schema change. If provisioning fails preserve secret and role state; do not reset blindly.

Worker uses fresh isolated `food-scan-live-<12hex>` topic with existing 3-partition creator, persistent manifest and directory `data/backend/streaming/i10_6b_worker_<12hex>`, local nonblocking flock, three separate AvailableNow checkpoint stages, explicit Java 17 and Spark 4.1.4. Derive cumulative canonical validated decisions from committed Parquet rather than fixture expectation. Verify contiguous offsets from zero, reasons, event schema and canonical metadata, consistent duplicate ID payload, exact historical events/coordinates, event-time windows against maximum event time minus two minutes, and no reported watermark drops. Only synthetic bounded in-order/no-late-loss workload supported: conflicting duplicates or late drops stop the worker, including cases where expired duplicates recur. Full-history collect capped at 10,000 rows per stage (not an ingestion or disk limit). Source digest covers sorted decisions, not raw invalid payload bytes. Prior per-partition prefixes checked against earlier digest; prior finalized groups cannot change. Revisions use existing database identity pattern, with new isolated suffix. Write local snapshot before publication, exclusive link of flushed temporary JSON, verify existing latest revision before next processing on resume. No new revision on identical cumulative input; exact previous snapshot required. No power-loss/transactional filesystem guarantee; no automatic recovery from damaged checkpoints, expired Kafka data or uncertain initial topic creation. Fresh demo uses old controlled three-wave fixtures, verifies decisions against original payload expectations and reads all earlier revisions after no-input cycle. Separate `--run-id` resumes same topic/paths for bounded serial cycles; `--init` prepares a fresh topic but must be seeded before first processing. No automated input producer in generic worker mode. Dashboard retains manual refresh and explicit revision selection; lexicographic topic order does not mean newest globally.

Authoring verification: both new modules compiled; worker pure tests (three cumulative revisions, unchanged no-input revision, coordinate rejection, immutable file write), writer mocked insert/replay/conflict/digest tests, existing I10.6a, I10.4b and I10.5 pure regressions passed. Live role provisioning, SQL privileges, Kafka/Spark pipeline, exact database readback, restart and timing unverified in authoring container (Docker/PySpark/Psycopg/Kafka client unavailable). User will run local tests. Expected demo cumulative deliveries 9/19/28/28, history 6/10/19/19, finalized 0/0/10/10, exactly three revisions. Controlled polling after demo can verify clean process restart with no inputs; actual failure recovery is separate I10.6d. No automatic dashboard refresh yet, no throughput or lag claims, no real user telemetry, no model/API/mobile changes. Next: verify demo and resume, then independent-arrival test, dashboard follow-latest per topic, controlled performance and recovery experiments. Do not commit generated data or secret.

## 4.32 I10.6b.2–3 — Observed restricted writer and worker results (29 November 2026)

User-supplied terminal output confirms writer credential ignore rule and no tracked credential path, both offline self-tests passed, PostgreSQL and Kafka healthy, and restricted writer provision/verification passed on five analytics tables and three catalogue tables. No catalogue access or UPDATE/DELETE on checked tables. Worker `2ab5f05a3690`, topic `food-scan-live-2ab5f05a3690`, local directory `data/backend/streaming/i10_6b_worker_2ab5f05a3690`. All four cycles passed, reader exact match each time, prior revisions verified at completion. Spark 4.1.4 connector dependencies cached. Stage query IDs stayed stable across cycles and run IDs changed. Zero reported watermark drops. Native-Hadoop fallback, state loading, AQE and missing-checksum warnings did not prevent successful execution; no independent checkpoint-integrity or failure-recovery guarantee.

| Cycle | New input | Received | Rejected | Duplicates | History | Finalized | Pending | Inserted | Cycle seconds | Publication seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| 1 | 9 | 9 | 3 | 0 | 6 | 0 | 6 | yes | 6.473177084 | 0.113985709 |
| 2 | 10 | 19 | 6 | 3 | 10 | 0 | 10 | yes | 3.169415917 | 0.083463500 |
| 3 | 9 | 28 | 6 | 3 | 19 | 10 | 9 | yes | 3.461518042 | 0.076461209 |
| 4 | 0 | 28 | 6 | 3 | 19 | 10 | 9 | no | 0.376344542 | 0.068509000 |

Run IDs `i10_6_stream_2ab5f05a3690_r000001` through `r000003`; final digest `16be7251a203459c8f9143b7946efc58cf605378c88f2458c68bce43d88a7d35`. This is a controlled small-workload timing, not a throughput or end-to-end latency benchmark. Earlier dashboard screenshot showed the I10.6a topic, not the new worker. An older terminal transcript contained a report v0.5 copy; user clarified it was not the current worker terminal. Preserve latest report, no repeat needed. Latest confirmed Git checkpoint remains ff0ab42; new files not yet confirmed committed.

## 4.33 I10.6b.4 — Independent arrival and dashboard follow-latest (prepared)

Reuse the verified worker unchanged. Initialize a fresh isolated topic with `streaming_worker --init`; use a new `live_demo.py` in the native integration environment to prepare the same three deterministic fixture waves, then send each from a different terminal. Seed wave 1 before starting worker (`--run-id ID --cycles 40 --interval 5` in Spark environment). For wave 2 and 3 require previous local snapshot and independently verified PostgreSQL readback before publishing; existing native helper verifies exact Kafka acknowledgement coordinates and watermarks. Exclusive intent and ack files prevent blind re-publication; stop and inspect if uncertain. Do not mix other publishers or use the old demo topic. Fixture timestamps are controlled event times, not actual scan times; no actual user events, no new API calls. Wave 3 deliberately advances event time by five minutes, demonstrating window finalization. Each wave is manually paced to isolate revisions; publishing during a cycle is allowed but only after previous snapshot has been verified. `--verify` requires three revisions, expected six metadata counts per revision, acknowledged waves and final unchanged no-input cycle; live tests pending.

Dashboard: preserve original CSS and all five views. Manual snapshot selection remains default. Optional Follow latest revision mode selects one worker ID and uses Streamlit fragment polling every five seconds in active session; each poll reads latest numeric revision of that worker only in a repeatable-read read-only transaction, verifies the snapshot digest, and displays last verified read UTC (not event time or publication time). Manual Refresh discovers newly created topics; follow mode cannot switch workers merely because another publishes. On read failure show error, not falsely fresh metrics. No Spark triggered from dashboard, no new dependencies. Actual browser fragment rendering/poll behavior, independent Kafka/Spark execution and DB verification remain pending; no guarantee of five-second end-to-end latency. Pure fixture/count oracle, original dashboard regression, worker offline regression, latest selection (mixed streams, numeric ordering, empty and unrelated inputs) and syntax checks passed in authoring container; Streamlit, Kafka, Spark and Psycopg not installed there. Five-second interval and 40 cycles are chosen for bounded local demonstration, not performance-optimized. No changes to serving backend, model or existing checkpoints. Next I10.6c measured scale, latency and lag, then I10.6d recovery.


## 4.34 I10.6b.4 — Observed independent arrival (29 November 2026)

User-supplied producer and worker outputs establish that all three offline regressions passed and the fresh worker `7151a8314500` processed 40 cycles successfully. Topic `food-scan-live-7151a8314500`; directory `data/backend/streaming/i10_6b_worker_7151a8314500`. Waves acknowledged 9, 10, 9 deliveries; partition high offsets progressed [3,3,3], [7,6,6], [10,9,9] with low offsets zero. Three exact database revisions and a final no-input cycle were independently verified by `live_demo --verify`. All 40 reader matches true, no watermark drops reported, three insertions and 37 unchanged cycles. Query IDs stable within the process. Final snapshot digest `45a497617b35c4e2352315ba34b4f94a5bd7e9f46cd9fe45f7bb660bd9e1b142`.

| Revision | Worker cycle | New deliveries | Received | Rejected | Duplicates | History | Finalized | Pending | Cycle s | Publication helper s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 9 | 9 | 3 | 0 | 6 | 0 | 6 | 5.337117916 | 0.120523500 |
| 2 | 27 | 10 | 19 | 6 | 3 | 10 | 0 | 10 | 2.078712791 | 0.077910709 |
| 3 | 31 | 9 | 28 | 6 | 3 | 19 | 10 | 9 | 2.434618666 | 0.078013958 |

Idle cycle median 0.362954500 s (range 0.331563000–0.428804292 s). Cycle timings exclude polling sleep and initial JVM setup outside the loop; not per-event latency or formal capacity evidence. Mac Spark state-store checksum warnings recur without preventing verified output. Full recovery testing remains pending. Dashboard screenshot shows correct new worker selected, follow-latest enabled, 28 deliveries, 19 historical, 16 scans, three prediction requests, six found, three predicted, six rejects and three duplicates. The final screenshot supports final rendering in follow mode but does not establish observed automatic transition timings. Duplicate sidebar captions are visible; remove the extra caption inside `render_snapshot` (also avoids writing outside fragment content). No change to styling, charts or data logic. Git checkpoint ff0ab42 remains last confirmed; newer sources pending commit.

## 4.35 I10.6c.1 — Controlled burst scaling pilot (prepared)

New `src/streaming/benchmark_i10_6c1_burst.py` runs from `.venv-integration`, invokes the unchanged Spark worker in `.venv`, uses three fresh topics/checkpoints per three-size sweep, and measures one cold process trial per size (100, 1000, 5000 deliveries). Every ten deliveries contain eight unique valid synthetic events, one exact duplicate, one malformed JSON. Same event time per trial; no final windows expected because the watermark does not advance. Existing 10,000-row cap remains unchanged. Each trial preloads the burst then starts the worker for two cycles with no sleep, verifying one exact snapshot (including aggregate tables, source digest, offsets), one idle cycle, no late drops and restricted reader readback; topic end offsets must remain unchanged. Acknowledgements checked per coordinate, no automatic retries after uncertainty; preserve topic, fixture, intent, logs and evidence. Producer callbacks are timed from enqueue to servicing, not broker-only latency. Cycle throughput = all deliveries / first worker cycle duration; includes validation, cumulative checks and publication, excludes JVM initialization. Report also includes producer rate, callback p50/p95, process wall time including idle cycle, last-ack-to-first verified worker-log observation (includes launch and polling overhead; 0.1 s observation polling), and send-start-to-first verified log observation. These are not individual event-to-dashboard latency measurements. Publication backlog is high offset minus verified snapshot next offset, not Kafka consumer-group committed lag. A single preloaded burst is not a sustained capacity or multi-node benchmark. Keep other workloads stopped; no serving or model changes. One trial per size is an exploratory scale check; later repeat matched trials and measure sustained independent waves/lag under load. Actual Kafka/Spark/PostgreSQL execution pending. Pure oracle tests for all sizes, balanced partitions, percentile and negative fixture; existing dashboard/worker regressions and syntax compilation passed in authoring environment. No service runtime test there. New dashboard patch removes only redundant sidebar caption; browser confirmation pending.

## 5. References

- Apache Kafka 4.1 quickstart: https://kafka.apache.org/41/getting-started/quickstart/
- Apache Kafka 4.1 Docker: https://kafka.apache.org/41/getting-started/docker/
- Official 4.1.2 single-node configuration reference: https://github.com/apache/kafka/blob/4.1.2/docker/examples/docker-compose-files/single-node/plaintext/docker-compose.yml
- Official 4.1.2 JVM Dockerfile: https://github.com/apache/kafka/blob/4.1.2/docker/jvm/Dockerfile
- ARM64 image listing: https://hub.docker.com/layers/apache/kafka/4.1.2/images/sha256-4a07b91bf81b35fcc2aaabf3ab6e72aba68d3bb782bce95baba826270c3648da
- Kafka 4.1.2 console formatter: https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/consumer/DefaultMessageFormatter.java
- Python client wheel: https://pypi.org/project/confluent-kafka/2.16.2/
- Python client API: https://docs.confluent.io/platform/current/clients/confluent-kafka-python/html/index.html
- librdkafka configuration: https://docs.confluent.io/platform/current/clients/librdkafka/html/md_CONFIGURATION.html
- Streamlit release: https://pypi.org/project/streamlit/1.67.0/
- Streamlit chart reference: https://docs.streamlit.io/develop/api-reference/charts/st.bar_chart
- Psycopg binary wheels: https://pypi.org/project/psycopg-binary/3.3.9/
- Prior project evidence: `docs/BACKEND_DEVELOPMENT_REPORT.md` revision 0.21, sections 2, 7.32–7.37 and 8.

## 6. Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1 | 2026-11-29 | Established independent streaming scope and parallel Android schedule; prepared local Kafka pilot and verification protocol. |

| 0.2 | 2026-11-29 | Recorded verified Kafka smoke/replay and prepared native Python protocol and versioned event pilot. |
| 0.3 | 2026-11-29 | Recorded native Kafka verification and resource snapshot; identified incomplete client-version field and prepared live API-derived event pilot. |
| 0.4 | 2026-11-29 | Recorded 15 verified API-derived events and prepared opt-in HTTP ingestion with controlled Kafka outage isolation. |

| 0.5 | 2026-11-29 | Recorded I10.2c initial watermark error and prepared bounded partition-readiness retry without weakening delivery assertions. |

| 0.6 | 2026-11-29 | Verified HTTP ingestion, invalid-event rejection and Kafka recovery; prepared bounded Spark Structured Streaming connector pilot. |
| 0.7 | 2026-11-29 | Verified 16-event Spark connector pilot, actual micro-batch timings and Git push 8fc324c; prepared live arrival and controlled checkpoint restart experiment. |

| 0.8 | 2026-11-29 | Recorded successful live 18-event stream and checkpoint restart; prepared separate strict validation and stateful deduplication pilot. |

| 0.9 | 2026-11-29 | Recorded verified strict validation and state-store deduplication; prepared isolated event-time window and late-arrival experiment. |
| 0.10 | 2026-11-29 | Recorded I10.3c2 first-wave JSON serialization failure and prepared strict UUID-safe reporting correction plus regression tests. |
| 0.11 | 2026-11-29 | Verified corrected window experiment and state eviction; prepared integrated typed historical Parquet and finalized-window pipeline with no-input rerun. |

| 0.12 | 2026-11-29 | Verified integrated 28-delivery historical pipeline and no-input rerun; prepared immutable PostgreSQL analytics snapshot and exact readback/repeat test. |

| 0.13 | 2026-11-29 | Verified PostgreSQL analytical snapshot and idempotent repeat; prepared restricted reader and local Streamlit dashboard. |

| 0.14 | 2026-11-29 | Verified restricted reader, original dashboard and Git checkpoint a77dd62; prepared cleaner dashboard and incremental immutable snapshot pilot. |

| 0.15 | 2026-11-29 | Verified three incremental snapshots and no-input repeat; prepared dashboard toolbar clearance and width-argument correction. |

| 0.16 | 2026-11-29 | Recorded user-confirmed dashboard layout, prepared source/Git preflight for I10.6b; orchestration not implemented. |

| 0.17 | 2026-11-29 | Recorded Git checkpoint ff0ab42; prepared restricted writer and bounded reusable orchestration; pure tests passed, live verification pending. |

| 0.18 | 2026-11-29 | Recorded verified restricted writer and automated worker; prepared independent waves and selected-topic dashboard auto-refresh. |

| 0.19 | 2026-11-29 | Recorded 40 successful independent worker cycles, corrected duplicate sidebar text, prepared bounded burst benchmark. |

## 4.36 I10.6c.1 — Observed burst scaling results (29 November 2026)

User terminal output confirms all offline tests passed, both containers healthy, and all three fresh-topic burst trials passed exact snapshot and restricted-reader checks. Preflight Docker stats were instantaneous: Kafka 594.5 MiB / 1.5 GiB, CPU 71.48%; PostgreSQL 75.31 MiB / 3.825 GiB, CPU 0.00%. Disk available 246 GiB. These are not peak or sustained utilization measurements. Whether all competing native processes were stopped was not independently checked. Results report `data/backend/streaming/i10_6c1_burst_029ee5428903.json`.

| Deliveries | Topic suffix | History | Duplicate | Rejected | Finalized | Pending | End offsets |
|---:|---|---:|---:|---:|---:|---:|---|
| 100 | 5d9fa250a867 | 80 | 10 | 10 | 0 | 80 | 34,33,33 |
| 1000 | e628a6cf3f94 | 800 | 100 | 100 | 0 | 800 | 334,333,333 |
| 5000 | fe88e31aa743 | 4000 | 500 | 500 | 0 | 4000 | 1667,1667,1666 |

All 6100 deliveries acknowledged; 4880 unique valid, 610 duplicates, 610 rejects. Each trial had one revision, exact reader match, and publication backlog [0,0,0]. Pending windows are not a publication backlog; all events in a trial share one event time and no watermark advancement is expected.

| Deliveries | Producer s | Producer deliveries/s | Callback p50 ms | Callback p95 ms | Cycle s | Cycle deliveries/s | Publication helper s | Idle cycle s | Send start to first verified log s | Worker wall s |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|100|0.516999291|193.423863|516.070500|516.915958|5.823423625|17.172029|0.116044542|0.407276458|9.917679291|10.739299417|
|1000|0.521746875|1916.638217|519.963437|521.325041|5.570942541|179.502839|0.078248209|0.415711292|8.349140833|9.265783416|
|5000|0.539959291|9259.957340|531.182229|537.482000|5.855604792|853.882763|0.077055709|0.522137292|8.688461833|9.274491583|

The 50x workload increase produced about 49.72x cycle throughput; cycle duration stayed near 5.6–5.9 s, suggesting fixed overhead dominates this small bounded range. Producer callback latency includes batching and callback servicing; publication helper includes restricted-reader verification. First verified log timing includes polling observation and cold process launch, not per-event or browser latency. Single trial per size, ascending order, no confidence intervals, no maximum-capacity or sustained-throughput claim. The existing worker rereads cumulative Parquet for reconciliation, so Spark incremental source consumption does not imply bounded total processing work. Git last confirmed ff0ab42; current source/report changes not yet committed. Dashboard duplicate-caption fix passed regression; no new browser screenshot supplied after the fix.

## 4.37 I10.6c.2 — Repeated closed-loop warm-worker benchmark (prepared)

Use new `src/streaming/benchmark_i10_6c2_repeated.py` in `.venv-integration`; it reuses existing burst workload fixtures, Kafka watermark helper, snapshot validation and unchanged Spark worker in `.venv`. Three sequential isolated trials, five waves of 1000 deliveries per trial (15000 total across trials, 5000 per worker below 10000 cap). Each wave has 800 unique valid, 100 duplicate and 100 invalid deliveries. Unique IDs across waves, duplicate pairs within waves, same UTC event time across each trial to isolate arrival workload from event-time watermark progression. No final windows expected. Explicit round-robin partitioning repeated per wave gives cumulative end offsets 1670,1665,1665. Start one worker for six cycles per trial (five input cycles and one idle), with 10-second sleep between cycles; send wave 1 before launch, subsequent waves only after observing the prior exact publication. Reuse one native producer per trial. Producer acknowledgements and topic offsets verified for every wave. If a wave splits across cycles or an idle cycle occurs unexpectedly, fail safely, preserve artifacts and inspect; no retries or automatic topic deletion. A split is a scheduling/experiment issue, not necessarily lost data. Independent fixture oracle verifies cumulative aggregate tables, source digests and offsets; verify all five local and database revisions exactly, persistent checkpoint IDs, distinct query run IDs, no late drops, and final idle without insertion. Measure per-wave enqueue-to-callback latency, producer throughput, cycle throughput, publication helper, first verified log after send and flush, offset-derived publication backlog before/after, idle overhead, and overall closed-loop rate from first send to last verified log (includes startup, polling sleep and harness). Report cold first cycle versus warm later cycles, median and empirical nearest-rank p95 across 12 warm cycles; small samples, dependence within each trial, no statistical confidence or production capacity claim. This is paced repeated load, not sustained open-loop saturation. Warm producer reuse differs from prior cold burst producer tests. Cumulative history grows across waves, so cold/warm contrast is descriptive, not a controlled isolation of startup alone. No service disruption, model, dashboard or schema changes. Offline self-tests (new cumulative oracles, offsets, phase and negative tests, previous burst and worker tests) passed in authoring environment. Live services unavailable there; actual execution pending on Mac.

```bash
.venv-integration/bin/python -m src.streaming.benchmark_i10_6c2_repeated --self-test
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
SPARK_LOCAL_IP=127.0.0.1 PYSPARK_PYTHON="$PWD/.venv/bin/python" \
.venv-integration/bin/python -m src.streaming.benchmark_i10_6c2_repeated --trials 3
```

Artifacts: per-topic `repeated_fixture.json`, `repeated_expected.json`, `repeated_intent_*.json`, `repeated_ack_*.json`, `repeated_result_*.json`, `repeated_worker.log`, `repeated_summary.json`, and overall `data/backend/streaming/i10_6c2_repeated_<id>.json`. Preserve local data and checkpoints, do not commit generated reports or credentials. Next: assess results, checkpoint recovery and publication failure experiments (I10.6d), then final demonstration. A separate open-loop rate/saturation test is optional if time and current bounded worker permit; do not overclaim this experiment as such.


## I10.6c.2 — Observed repeated benchmark results

Date: 29 November 2026.

- Independent trials: 3/3 passed.
- Total deliveries: 15,000.
- Unique valid events: 12,000.
- Duplicates removed: 1,500.
- Invalid deliveries rejected: 1,500.
- Exact snapshot revisions: 15/15.
- Median cold cycle: 5.883464 seconds.
- Median warm cycle: 2.425338 seconds.
- P95 warm cycle: 2.516650 seconds.
- Median warm throughput: 412.313836 deliveries/s.
- Median warm send-to-verified-log latency: 12.425715 seconds.
- Median closed-loop throughput: 85.869066 deliveries/s.
- Publication backlog after every wave: zero.

The experiment used paced waves with a ten-second polling
interval, not unrestricted sustained traffic.

Evidence:
data/backend/streaming/i10_6c2_repeated_97318d92ac42.json

Next: I10.6d failure and recovery experiments.

### Additional repeated-benchmark evidence and Git checkpoint (29 November 2026)

User terminal logs confirm three independent topics (suffixes dbf5c15daa0b, cdbfe1b53544, 0e578b0c4182), five exact revisions each, 5000 acknowledged deliveries per topic, 4000 unique valid, 500 rejects and 500 duplicates, zero finalized and 4000 pending events per topic. Publication backlog [0,0,0] after all 15 waves; event-time pending is distinct from publication backlog. Per-trial first-send to last-verified-log times 58.860757, 58.228187, 57.843023 s; closed-loop rates 84.946240, 85.869066, 86.440849 deliveries/s. Final idle cycles 0.560847, 0.502821, 0.577990 s. Warm/cold median duration ratio approximately 2.43; contrast is descriptive with cumulative history and startup differences. Warm producer callbacks reflect batch servicing and short local burst durations, not sustainable Kafka capacity. No additional open-loop saturation experiment required for the bounded prototype scope. Git push confirmed ff0ab42..4e57692 on feature/bda-dl-integration; eight intended files, clean local status and matching remote-tracking HEAD; all three checked credential files untracked and ignored. Report v0.21 committed. No main or mobile branch update reported.

## 4.38 I10.6d.1 — Controlled worker restart and offline backlog recovery (prepared)

New module `src/streaming/test_i10_6d1_worker_restart.py`; no existing source, database schema, role, Docker or dependency changes. Use existing verified three-wave fixture from I10.6a/b, with malformed deliveries, duplicates and event-time advancement. Create a fresh topic and worker directory using the existing initializer. All four worker invocations are separate bounded Python processes, each runs one cycle and exits normally. Wave 1 is sent before initial launch; waves 2 and 3 are sent only after the preceding worker has exited successfully, and database revisions must stay unchanged during offline arrival. Fourth process restarts with no new input. Reuse the same checkpoint paths, topic, and local snapshots across all four processes. No artificial outage of Kafka or PostgreSQL; do not delete any data or reset offsets.

| Process | New Kafka deliveries | Received cumulative | History | Rejects | Duplicates | Finalized | Pending | New revision |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 9 | 9 | 6 | 3 | 0 | 0 | 6 | 1 |
| 2 | 10 | 19 | 10 | 6 | 3 | 0 | 10 | 2 |
| 3 | 9 | 28 | 19 | 6 | 3 | 10 | 9 | 3 |
| 4 | 0 | 28 | 19 | 6 | 3 | 10 | 9 | none |

Require exact Kafka acknowledgements and offsets; independently compute full snapshot oracle from fixture validation and event-time window counts, compare local snapshot bytes across restarts and all database revisions through restricted reader. Verify startup reconciliation of prior published revision is non-inserting, unchanged query IDs with distinct query run IDs for validation/history/windows, exact per-stage input counts (9/9/6, 10/10/4, 9/9/9, 0/0/0) and zero late drops. Require publication backlog zero after each process, three exact cumulative revisions, final no-input cycle unchanged. Record worker process wall time (startup, processing, shutdown), cycle time, publication reconciliation, offline backlog by partition. Process timeout 300 seconds; on timeout terminate only that spawned process group and stop experiment; preserve evidence, no automatic retries. Reuses repeated benchmark sender, which creates exclusive intent/ack files; do not resend after uncertain delivery. Artifacts in fresh `data/backend/streaming/i10_6b_worker_<id>/`: restart fixture/oracles, per-process logs, per-step results, snapshots and checkpoints, `restart_summary.json` on success. Existing verified runs unchanged.

Offline tests: restart oracle, no-input phase, checkpoint identity and negative checks passed; existing worker, independent waves and repeated benchmark regression tests passed in authoring container; syntax compiled. Live Kafka/Spark/PostgreSQL unavailable in authoring environment; Mac execution pending. This tests graceful process restarts with broker retention intact, not abrupt process death, broker outage, failed database transaction, or production fault tolerance. Next I10.6d.2 controlled database publication failure and recovery, then I10.6d.3 Kafka interruption/backlog recovery. Commit verified recovery tests together after results, not before.

```bash
.venv-integration/bin/python -m src.streaming.test_i10_6d1_worker_restart --self-test
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
SPARK_LOCAL_IP=127.0.0.1 PYSPARK_PYTHON="$PWD/.venv/bin/python" \
.venv-integration/bin/python -m src.streaming.test_i10_6d1_worker_restart --run
```

Revision notes: v0.20 prepared repeated workload; v0.21 recorded repeated results and was pushed at 4e57692; v0.22 records checkpoint and prepares controlled worker restart test.


## 4.39 I10.6d.1 — Observed controlled worker restart results (29 November 2026)

User-supplied terminal output confirms all three offline regression tests, healthy PostgreSQL/Kafka and eight scoped writer permission checks. Worker `2bae6104e30e`, topic `food-scan-live-2bae6104e30e`. Four separate normally exiting processes, three controlled restarts, all checks passed. Three cumulative snapshots, no new insertion on idle restart; prior snapshots, checkpoint identities and exact backlog recovery verified by test success. Final counts: 28 received, 19 historical, 6 rejected, 3 duplicates, 10 finalized, 9 pending. Publication backlog zero after each process.

| Process | Acknowledged new deliveries | Backlog before by partition | Cycle seconds | Process wall seconds | Startup reconciliation seconds |
|---|---:|---|---:|---:|---:|
| Initial | 9 | [3,3,3] | 5.737275 | 9.267153 | N/A |
| Restart 1 | 10 | [4,3,3] | 4.901681 | 7.638182 | 0.081302 |
| Restart 2 | 9 | [3,3,3] | 5.063933 | 8.146254 | 0.071674 |
| Idle restart | 0 | [0,0,0] | 1.918433 | 4.801217 | 0.071683 |

All three startup reconciliations returned inserted=false and reader_exact_match=true. Evidence: `data/backend/streaming/i10_6b_worker_2bae6104e30e/restart_summary.json`. These are whole-process and cycle durations, not outage-to-recovery SLA. No forced crash or database/broker outage was exercised. Previous pushed commit `4e57692` remains the checkpoint; recovery test/report not yet pushed.

## 4.40 I10.6d.2 — Controlled PostgreSQL publication failure and saved snapshot recovery (prepared)

New test-only module `src/streaming/test_i10_6d2_postgres_recovery.py`. No change to normal worker, publisher, Kafka settings, dashboard, database schema or credentials. Explicit `--confirm-local-outage` is mandatory. Use only the isolated local development database; stop FastAPI, Streamlit and other workers or database clients first. Keep Kafka healthy. The outage affects the entire local PostgreSQL service, including catalogue access, so do not run alongside Android integration or another user's work. The script uses existing Compose service `postgres`; it checks one existing healthy container and preserves its ID. No remove, recreate, volume deletion, or role reset.

Use a fresh three-wave fixture/topic and directory. Baseline steps 1–2 publish and verify revisions 1 and 2 (19 deliveries, 10 historical, 6 rejected, 3 duplicates). Send wave 3 (9 more deliveries). A test-only child wraps the original worker's publication function, allowing startup reconciliation as usual but pausing at revision 3 after the worker has completed Spark processing and saved its immutable local snapshot. Parent checks all three local snapshots against the oracle and prior byte hashes, confirms only two database revisions and expected Kafka high offsets. Parent stops PostgreSQL, verifies original container not running and host port 5432 refuses connections, then releases child to call the original publisher. Require actual native-helper psycopg OperationalError with connection refused, nonzero child exit, and no successful cycle record for failed publication; do not treat arbitrary exception as intended failure. Parent terminates its own child group on timeout and attempts to start the same PostgreSQL container in finally after any stop attempt. A hard kill or Docker failure may require manual `docker compose -f infra/compose.yaml start --wait --wait-timeout 180 postgres`. No automatic retry of event delivery.

After PostgreSQL healthy, verify original container ID, exactly two database revisions and all three local snapshots unchanged. Restart normal worker with same topic/checkpoints: startup reconciliation must insert revision 3 and independently read back exactly; subsequent processing cycle must have zero inputs for all three stages, zero late drops and inserted=false. Check prior revisions and local bytes, stable checkpoint identities, final Kafka offsets, three exact database revisions, 28 received / 19 history / 6 rejected / 3 duplicates / 10 finalized / 9 pending. Publication backlog zero. Record actual connection-failure duration, database start-to-healthy duration, recovery process wall time, startup publication helper duration and idle cycle time. Persist logs, intent, boundary and failure markers, expected snapshots and `postgres_recovery_summary.json` only on success. No live measurements yet.

Offline verification in authoring environment: new pending-snapshot oracle, connection-refusal classification, recovery insertion, zero replay inputs and byte-immutability negative tests passed. Existing restart, worker and writer self-tests passed; new source syntax compiled. Docker and live services unavailable here; real fault injection and recovery remain pending on Mac. This is a connection failure before a transaction begins, not a failure midway through a transaction, ambiguous commit, abrupt host loss, or production exactly-once guarantee. Test uses deterministic pause only in test child and bounded local fixture. Parent finally attempts restoration but cannot guarantee recovery if Docker is unavailable or the orchestrator is forcibly killed.

```bash
.venv-integration/bin/python -m src.streaming.test_i10_6d2_postgres_recovery --self-test
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
SPARK_LOCAL_IP=127.0.0.1 PYSPARK_PYTHON="$PWD/.venv/bin/python" \
.venv-integration/bin/python -m src.streaming.test_i10_6d2_postgres_recovery --run --confirm-local-outage
```

Next: I10.6d.3 Kafka interruption and backlog recovery. Commit verified recovery tests and report together after all three experiments, not before.


## 4.41 I10.6d.2 — Observed PostgreSQL publication recovery results (29 November 2026)

User-supplied terminal output confirms all four offline tests, healthy Kafka/PostgreSQL and all eight scoped writer permission checks. Fresh worker `f349d20bd314`, topic `food-scan-live-f349d20bd314`. Baseline revisions 1 and 2 published successfully (9 then 19 cumulative deliveries); baseline process wall times 13.792335 and 7.398911 s. Third wave of nine acknowledged deliveries was processed into an immutable local revision 3 before stopping PostgreSQL. Only revisions 1 and 2 were present in the database at the fault boundary. The real publication helper failed with connection refused, child return code 1, failure duration 0.107480 s. Original PostgreSQL container `2bebb5032e39306faad3be99c2e0a73bec9f9358c3d0aeaa36247150439b2ea6` restored; start-to-healthy 5.786977 s. Verified that only revisions 1 and 2 existed after database restoration, before worker recovery. Startup reconciliation inserted revision 3 with exact restricted-reader verification in 0.078947 s; recovery process wall time 4.743227 s, recovery cycle 2.079962 s. Validation/history/windows each had zero new input rows; no Kafka deliveries resent. All three final revisions exact, previous snapshot bytes unchanged, backlog [0,0,0]. Final counts: 28 received, 19 history, 6 rejected, 3 duplicates, 10 finalized, 9 pending. Evidence: `data/backend/streaming/i10_6b_worker_f349d20bd314/postgres_recovery_summary.json`. Single controlled failure before transaction, not uncertain commit or production availability SLA. Test-only pause at publication boundary; no change to normal worker. Recovery tests not yet committed; last pushed checkpoint 4e57692.

## 4.42 I10.6d.3 — Controlled Kafka interruption and retained-backlog recovery (prepared)

Add `src/streaming/test_i10_6d3_kafka_recovery.py` only; normal worker, schema, dashboard and dependencies unchanged. Reuse the verified three-wave fixture and full snapshot oracle from I10.6d.1. Explicit `--confirm-local-outage` required. Stop FastAPI, Streamlit and all other Kafka clients/workers before running; do not interrupt Android integration or other users. Keep PostgreSQL online. Create fresh isolated topic and worker directory with existing initializer; preserve original broker container ID and verify both services healthy. Process wave 1 (9 deliveries, revision 1) with one normal worker process that exits. Send and acknowledge wave 2 (10 deliveries) while worker offline, confirm cumulative highs [7,6,6], publication backlog [4,3,3], and only revision 1 in PostgreSQL. Replay all 19 Kafka keys and payloads byte-for-byte with a temporary explicitly assigned native consumer, no commits. Stop only existing Kafka Compose service, confirm stopped container and refused host TCP connection. New native consumer watermark lookup must fail with an allowed connection/transport/timeout error, not arbitrary exception; PostgreSQL remains healthy and revision 1 is read back exactly. Finally attempt to start same Kafka container, verify original ID and health. If manually interrupted and broker remains stopped, use `docker compose -f infra/compose.kafka.yaml start --wait --wait-timeout 180 kafka`. No volume deletion or container recreation.

After restart verify unchanged watermarks, exact replay of all 19 retained records and unchanged revision 1. Restart original worker with its existing checkpoints; require exactly wave 2 inputs (validation/history/windows 10/10/4), correct revision 2 and zero remaining publication backlog. Send wave 3 only after that verification, process with another normal worker invocation, verify revision 3 (28 deliveries, 19 history, 6 rejects, 3 duplicates, 10 finalized, 9 pending). Replay all 28 keys/payloads against the fixture, then restart with no new inputs: no new snapshot. Verify stable checkpoint identities, distinct query run IDs, zero late drops, exact PostgreSQL readback of all revisions, prior snapshot bytes unchanged, and persisted cycle evidence. Store fault intent/probe, fixture, oracles, per-process logs, and `kafka_recovery_summary.json` on success under new worker directory. Record consumer probe duration, broker start-to-healthy duration, replay and recovery process timings. Never blindly retry uncertain delivery. Retention is 24h; no deliberate retention expiration.

Offline checks: syntax compiled; replay oracle, ten-delivery backlog, final coordinates and five negative checks passed; existing worker restart, PostgreSQL recovery and worker self-tests passed. Live Docker/Kafka/Spark/PostgreSQL unavailable in authoring environment; live execution pending. Design choice: worker is offline for the entire broker interruption, to isolate persistence and backlog recovery with bounded native consumer failure. No active Spark query reconnect, sends during outage, ambiguous acknowledgements, broker replication failover or exactly-once guarantee. Earlier I10.2c separately tested API fault isolation and producer reconnection. Next commit recovery test sources and updated report after verified results, then I11 final integration.

```bash
.venv-integration/bin/python -m src.streaming.test_i10_6d3_kafka_recovery --self-test
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
export PATH="$JAVA_HOME/bin:$PATH"
SPARK_LOCAL_IP=127.0.0.1 PYSPARK_PYTHON="$PWD/.venv/bin/python" \
.venv-integration/bin/python -m src.streaming.test_i10_6d3_kafka_recovery --run --confirm-local-outage
```


## 4.43 I10.6d.3 — Observed Kafka interruption and retained-backlog recovery (29 November 2026)

User terminal output confirms all four offline regression tests, initially healthy PostgreSQL and Kafka, and all eight scoped writer checks. Worker `33156727a09d`, topic `food-scan-live-33156727a09d`. First wave (9 deliveries) published revision 1. Second wave (10 deliveries) acknowledged while worker offline. Before and after broker restart all 19 records were exactly replayed with unchanged high offsets [7,6,6]; unpublished backlog [4,3,3] survived. The native consumer probe failed with `_ALL_BROKERS_DOWN` (code -187), as intended. PostgreSQL revision 1 remained unchanged during interruption. Original Kafka container restored and healthy; original PostgreSQL container retained. Restarted worker published revision 2, then processed the third wave into revision 3; fourth invocation with no new input inserted nothing. Stable checkpoint identities, prior snapshot bytes and three exact database revisions verified. Final high offsets [10,9,9], 28 exact retained records; publication backlog [0,0,0]. Final metadata: 28 received, 19 historical, 6 rejected, 3 duplicates, 10 finalized, 9 pending. Pending event-time windows are not unpublished Kafka backlog.

| Measurement | Observed seconds |
|---|---:|
| Native consumer unavailable probe | 5.005637 |
| Broker start to healthy | 6.818631 |
| Retained 19-record replay before outage | 0.007437 |
| Retained 19-record replay after restart | 0.019578 |
| Backlog recovery worker cycle | 4.589944 |
| Backlog recovery worker process wall time | 7.221655 |
| Final 28-record replay | 0.014577 |
| Idle restart process wall time | 4.759165 |

Transient coordinator-load warning during wave 3 was followed by all nine acknowledgements; no additional retry was initiated by the user. The connection-refused logs during the deliberate outage were expected. These timings are scoped measurements, not total outage duration or an availability SLA. No active Spark query reconnect was tested: worker offline throughout outage. Only previously acknowledged deliveries, same single broker and persistent volume; no replication failover, ambiguous acknowledgements, or end-to-end exactly-once claim.

Evidence: `data/backend/streaming/i10_6b_worker_33156727a09d/kafka_recovery_summary.json` (path and results reported by user; raw file remains local).

## 4.44 Streaming implementation checkpoint and I11 handoff

I10.1–I10.6d complete for the defined bounded local prototype scope. Three recovery experiments verified: controlled worker restart (I10.6d.1), PostgreSQL connection failure before transaction with saved snapshot recovery (I10.6d.2), and Kafka interruption with retained backlog (I10.6d.3). Prior performance checkpoint `4e57692`; recovery tests and revision 0.25 ready to commit on `feature/bda-dl-integration`, push not yet confirmed. Preserve all raw experiment evidence locally; do not commit credentials, datasets, virtual environments or checkpoint directories.

I11 remains pending: inventory current serving and Android integration contracts, prepare a reproducible local startup/health checklist, demonstrate barcode lookup and ingredient-based prediction, demonstrate separate synthetic event ingestion through Kafka/Spark/Parquet/PostgreSQL/Streamlit, and verify final cross-component integration and documentation. Android automatic telemetry is not implemented or verified; no raw OCR, personal identifiers or real-user scan collection. Preserve existing model and API contracts; coordinate with Member 3 before altering mobile code. Browser refresh timing has not been independently measured. No further streaming performance or fault tests are required for the agreed prototype scope; production scalability, availability and security remain outside the validated scope.

Revision 0.25: recorded observed Kafka recovery results, closed bounded streaming reliability scope, and prepared recovery Git checkpoint. No source changes.


## 4.45 I11.1 — Local startup and health verification (prepared, 2 December 2026)

User terminal output confirms recovery checkpoint `ce64654`, branch `feature/bda-dl-integration`, remote advanced from `4e57692`, four intended files committed (776 additions, two deletions), clean synchronized branch, checked credentials ignored and untracked. Revision 0.25 remains the prior experimental record. Review 1 presentation prepared separately; no change to the verified pipeline.

Add `src/integration/local_demo.py`, a standard-library command wrapper, launched using `.venv-integration/bin/python -m src.integration.local_demo COMMAND` from repository root. `infra` starts only the existing Compose PostgreSQL and Kafka containers and checks health; no creation, recreation, deletion or volume operation. `check` verifies three existing virtual environments, four ignored/untracked credential paths, Java 17, required imports, container health, native Kafka advertised listener, and existing restricted API/reader/writer verification commands. The latter may preserve their existing evidence reports or write a missing report according to original implementation; no new role provisioning or catalogue mutation intended. `api` launches existing serving-only FastAPI on loopback port 8000; `smoke` checks API version/routes and seven HTTP fixtures (health, known/absent/ambiguous/invalid barcodes, manual Milk prediction and unreviewed OCR rejection). The health endpoint alone is not model readiness. `dashboard` launches existing Streamlit on loopback port 8501; `stream-demo` launches the existing isolated four-cycle synthetic worker demo with Java 17 and the Spark environment. Foreground commands replace the wrapper process; stop with Ctrl+C. No background process management, no port killing, no public bind.

Offline compilation, mocked HTTP contract with four negative checks, and three mocked launch command checks passed in authoring environment. Live Docker, macOS Java discovery, API/model, Spark and browser verification pending. Do not interpret mock results as actual system health. No change to model weights, API contract, ingestion routes, worker, database schema or dashboard. This is a local launcher, not an installer; assumes all previously verified environments, catalogue, model artifacts, roles and evidence already exist. No new dependencies. Streaming demo remains native synthetic producer, separate from serving API. No automatic Android telemetry; event API topic naming and worker topic naming are distinct and must not be silently merged. Next I11.2 integrated serving demonstration and explicit synthetic analytics demonstration, followed by Android coordination. No push until live checks pass and report updated.


## 4.46 I11.1 — User-confirmed startup verification (2 December 2026)

User stated that everything worked as expected and requested the next step. Record I11.1 as user-confirmed; no individual command logs, new worker ID, browser evidence or timings supplied for this execution. Latest confirmed remote checkpoint remains `ce64654`. Startup utility and report changes not yet confirmed committed.

## 4.47 I11.2 — Integrated serving and API-derived synthetic analytics (prepared)

New `src/integration/test_i11_2_integrated_demo.py` reuses the I11.1 local HTTP client, existing schema, bounded worker, native burst publication helper and restricted analytics reader. With FastAPI running on loopback 8000, verify ten fixed API 0.3.0 cases: known barcode and its alias, found with missing recorded NOVA, absent, ambiguous, invalid barcode, manual Milk, reviewed synthetic Milk OCR, unreviewed Milk OCR and reviewed synthetic suspicious OCR (`aoa`). Check HTTP and JSON semantics, no hidden predictions for withheld inputs, original prediction mode, four finite percentage scores and class consistency. No automatic model inference on product lookup. The fixture is not an OCR accuracy or model accuracy test.

Explicitly map only approved metadata from these controlled requests to ten schema-valid synthetic events (six barcode, four prediction). Assign a common synthetic event timestamp; not a capture of real event time or mobile activity. Add one exact duplicate delivery and one malformed JSON delivery; fresh worker-compatible topic, three partitions with four deliveries each. Expected received 12, rejected 1, duplicates 1, unique history 10, finalized 0, pending 10. Expected barcode outcomes: found 3, absent 1, ambiguous 1, invalid 1; prediction outcomes: predicted 2, needs_review 1, invalid_ingredients 1. Recorded NOVA: group 1 twice, missing once (stored group 0 internally); predicted NOVA: group 1 twice. Product counts: known GTIN twice (distinct event IDs for alias), missing-NOVA GTIN once. Common timestamp intentionally leaves minute windows pending.

Run existing worker for two cycles, verify one revision, no-input second cycle, zero late drops, exact local and restricted-reader database snapshots including all four aggregate tables, final Kafka offsets [4,4,4] and zero publication backlog. Rerun serving smoke and confirm known product unchanged. Save fixture, oracle, acknowledgement, worker log, cycle records and integrated_demo_summary.json in new local worker directory. No raw ingredient text, full HTTP response, user identifiers, images or scores in event records; known product is compared only in memory. Do not resend on uncertain delivery. API and dashboard may stay running, but no concurrent request-load or browser refresh timing benchmark is claimed; API is explicitly checked before and after worker processing. No use of `/scan-events` in this test; native synthetic producer is intentional and does not imply automatic application telemetry.

Offline verification in authoring environment: ten mock cases, exact aggregate oracle, four negative checks, existing launcher, worker and burst self-tests passed. Live infrastructure and browser testing pending. No changes to existing API, model, worker, dashboard, schema or credentials. Run `.venv-integration/bin/python -m src.integration.test_i11_2_integrated_demo --self-test`, then `--run` with existing FastAPI and healthy infrastructure. Java 17 selected by existing launcher helper. Review new topic in Streamlit. Next: confirm results and commit I11.1/2 together, then coordinate Android integration.
