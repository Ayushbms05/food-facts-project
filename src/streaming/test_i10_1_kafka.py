"""I10.1 local Kafka smoke test. Uses Docker CLI; no Python Kafka package."""
import json
import socket
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ['docker', 'compose', '-f', str(ROOT / 'infra/compose.kafka.yaml')]
BOOTSTRAP = 'kafka:19092'


def run(args, payload=None):
    result = subprocess.run(args, input=payload, text=True, capture_output=True,
                            timeout=150, check=False, cwd=ROOT)
    if result.returncode:
        raise RuntimeError(f'Command failed ({result.returncode}): {args}\n{result.stdout}\n{result.stderr}')
    return result.stdout.strip()


def kafka(tool, *args, payload=None):
    return run(COMPOSE + ['exec', '-T', '-e', 'KAFKA_HEAP_OPTS=-Xms64m -Xmx128m',
                          'kafka', '/opt/kafka/bin/' + tool + '.sh',
                          '--bootstrap-server', BOOTSTRAP, *args], payload)


def main():
    out = ROOT / 'data/backend/streaming/i10_1_kafka_report.json'
    if out.exists():
        raise FileExistsError(f'Existing report: {out}; preserve it before repeating.')
    cid = run(COMPOSE + ['ps', '-q', 'kafka'])
    assert cid and '\n' not in cid, 'Expected one Kafka container'
    state = run(['docker', 'inspect', '--format', '{{.State.Health.Status}}', cid])
    assert state == 'healthy', state
    image_id = run(['docker', 'inspect', '--format', '{{.Image}}', cid])
    platform = run(['docker', 'image', 'inspect', '--format', '{{.Os}}/{{.Architecture}}', image_id])
    assert platform == 'linux/arm64', f'Unexpected image platform: {platform}'
    with socket.create_connection(('127.0.0.1', 9092), timeout=5):
        pass
    print('PASS: broker healthy, ARM64 image and host TCP port reachable', flush=True)
    topic = 'food-scan-smoke-' + uuid.uuid4().hex[:12]
    kafka('kafka-topics', '--create', '--topic', topic, '--partitions', '1',
          '--replication-factor', '1', '--config', 'retention.ms=86400000')
    desc = kafka('kafka-topics', '--describe', '--topic', topic)
    print(desc, flush=True)
    assert 'PartitionCount: 1' in desc and 'ReplicationFactor: 1' in desc, desc
    events = [{'event_id': str(uuid.uuid4()), 'origin': 'synthetic',
               'event_type': 'smoke_test', 'sequence': i,
               'timestamp': datetime.now(timezone.utc).isoformat()}
              for i in range(3)]
    payload = '\n'.join(json.dumps(e, separators=(',', ':')) for e in events) + '\n'
    start = time.perf_counter()
    kafka('kafka-console-producer', '--topic', topic, '--producer-property', 'acks=all',
          payload=payload)
    print('PASS: published three synthetic messages', flush=True)
    reads = []
    for attempt in range(2):
        raw = kafka('kafka-console-consumer', '--topic', topic, '--partition', '0',
                    '--offset', '0', '--max-messages', '3', '--timeout-ms', '20000',
                    '--property', 'print.offset=true')
        rows = []
        for line in raw.splitlines():
            offset, value = line.split('\t', 1)
            rows.append({'offset': int(offset.split(':', 1)[1]), 'value': json.loads(value)})
        assert rows == [{'offset': i, 'value': e} for i, e in enumerate(events)], rows
        reads.append(rows)
        print(f'PASS: read {attempt+1}: offsets 0, 1, 2 and all payloads match', flush=True)
    report = {'experiment': 'I10.1', 'image': 'apache/kafka:4.1.2', 'image_id': image_id,
              'platform': platform, 'container_id': cid, 'topic': topic,
              'topic_description': desc, 'published': events, 'reads': reads,
              'elapsed_seconds_including_cli_startup': time.perf_counter()-start,
              'host_tcp_reachable': True, 'passed': True,
              'limitations': ['Host TCP only; Kafka protocol verified inside container, not from host Python/Spark.',
                              'Three synthetic messages, one partition, one broker; replay only, no restart or load test.',
                              'No FastAPI, PostgreSQL, model or Android changes.']}
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('x') as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
    print(f'Report: {out.relative_to(ROOT)}')
    print('SUCCESS: Kafka topic, three messages and replay verified.')


if __name__ == '__main__':
    main()
