# Food Facts — Real-time Big Data Analytics Pipeline

**Living technical report | Revision 0.2 | 29 November 2026 | I10.1 verified; I10.2a prepared**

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
| I10.2 | Versioned event schema, native Python producer/consumer, simulator, controlled FastAPI event ingestion | I10.2a prepared; remaining planned |
| I10.3 | Spark Kafka connector, streaming parse/validation and time-window aggregation | Planned |
| I10.4 | Historical Parquet and PostgreSQL analytics schema, idempotent persistence | Planned |
| I10.5 | Streamlit dashboard using measured results | Planned |
| I10.6 | Performance, lag, duplicate handling, restart and recovery tests | Planned |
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

## 5. References

- Apache Kafka 4.1 quickstart: https://kafka.apache.org/41/getting-started/quickstart/
- Apache Kafka 4.1 Docker: https://kafka.apache.org/41/getting-started/docker/
- Official 4.1.2 single-node configuration reference: https://github.com/apache/kafka/blob/4.1.2/docker/examples/docker-compose-files/single-node/plaintext/docker-compose.yml
- Official 4.1.2 JVM Dockerfile: https://github.com/apache/kafka/blob/4.1.2/docker/jvm/Dockerfile
- ARM64 image listing: https://hub.docker.com/layers/apache/kafka/4.1.2/images/sha256-4a07b91bf81b35fcc2aaabf3ab6e72aba68d3bb782bce95baba826270c3648da
- Kafka 4.1.2 console formatter: https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/consumer/DefaultMessageFormatter.java
- Python client wheel: https://pypi.org/project/confluent-kafka/2.16.2/
- Python client API: https://docs.confluent.io/platform/current/clients/confluent-kafka-python/html/index.html
- Prior project evidence: `docs/BACKEND_DEVELOPMENT_REPORT.md` revision 0.21, sections 2, 7.32–7.37 and 8.

## 6. Revision history

| Revision | Date | Change |
|---|---|---|
| 0.1 | 2026-11-29 | Established independent streaming scope and parallel Android schedule; prepared local Kafka pilot and verification protocol. |

| 0.2 | 2026-11-29 | Recorded verified Kafka smoke/replay and prepared native Python protocol and versioned event pilot. |
