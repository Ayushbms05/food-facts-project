"""Live Kafka micro-batches and a controlled Spark query restart (synthetic only)."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4
from .scan_event_schema import fixtures, validate_event

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'data/backend/streaming'
REPORT = BASE / 'i10_3b_live_stream_report.json'
PACKAGE = 'org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.4'
BOOTSTRAP = '127.0.0.1:9092'
MODULE = 'src.streaming.test_i10_3b_live_stream'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def write_json(path, obj):
    with path.open('x') as out:
        json.dump(obj, out, indent=2)
        out.write('\n')


def wave(number):
    indices = [(0,1,2,3,8,9), (4,5,6,7,10,11), (0,1,3,6,8,10)][number]
    events = fixtures()
    return [{'partition':i % 3, 'offset':number*2+i//3, 'event':events[j]}
            for i,j in enumerate(indices)]


def expected_map(records):
    result = {}
    ids = set()
    for r in records:
        coord = (r['partition'], r['offset'])
        e = validate_event(r['event'])
        require(type(coord[0]) is int and coord[0] in (0,1,2) and
                type(coord[1]) is int and coord[1] >= 0 and coord not in result,
                'Invalid or duplicate expected coordinate')
        require(e['event_id'] not in ids, 'Duplicate expected event ID')
        ids.add(e['event_id'])
        result[coord] = e
    return result


def verify_rows(rows, records, topic):
    expected = expected_map(records)
    observed = {}
    for r in rows:
        coord = (r['partition'], r['offset'])
        e = validate_event(json.loads(r['value']))
        require(r['topic'] == topic and coord in expected and coord not in observed,
                'Unexpected or repeated Kafka coordinate in saved output')
        require(r['key'] == e['event_id'] and e == expected[coord], 'Payload/key mismatch')
        observed[coord] = e
    require(observed == expected, 'Missing or extra saved records')
    return observed


def native(action, topic, path=None):
    """Runs ONLY under existing .venv-integration; no Python Kafka dependency in Spark."""
    from confluent_kafka import Producer, Consumer, TopicPartition, KafkaException
    from confluent_kafka.admin import AdminClient, NewTopic
    require(re.fullmatch(r'food-scan-live-[0-9a-f]{12}',topic), 'Only isolated live pilot topics permitted')
    admin = AdminClient({'bootstrap.servers':BOOTSTRAP,'socket.timeout.ms':5000})
    def offsets():
        deadline = time.monotonic()+30
        while True:
            c = Consumer({'bootstrap.servers':BOOTSTRAP,'group.id':'live-check-'+uuid4().hex,
                          'enable.auto.commit':False,'enable.auto.offset.store':False,
                          'allow.auto.create.topics':False})
            try:
                def remaining():
                    return max(.1,min(5,deadline-time.monotonic()))
                meta = c.list_topics(topic=topic,timeout=remaining()).topics.get(topic)
                if meta is not None and meta.error is not None:
                    raise KafkaException(meta.error)
                if meta is not None and set(meta.partitions)=={0,1,2}:
                    for p in meta.partitions.values():
                        if p.error is not None:
                            raise KafkaException(p.error)
                        require(len(p.replicas)==1, 'Wrong replication factor')
                    if all(p.leader in p.isrs and p.leader >= 0 for p in meta.partitions.values()):
                        return [list(c.get_watermark_offsets(TopicPartition(topic,p),timeout=remaining(),cached=False)) for p in range(3)]
            except KafkaException as exc:
                if not exc.args or exc.args[0].code() not in (3,5,6,7,-185):
                    raise
            finally:
                c.close()
            require(time.monotonic()<deadline,'Partition readiness timed out')
            time.sleep(min(1,max(0,deadline-time.monotonic())))
    if action == 'create':
        require(topic not in admin.list_topics(timeout=10).topics,'Topic already exists; preserve it')
        admin.create_topics([NewTopic(topic,num_partitions=3,replication_factor=1,
            config={'retention.ms':'86400000','min.insync.replicas':'1'})],
            operation_timeout=10,request_timeout=15)[topic].result(timeout=20)
        require(offsets()==[[0,0]]*3,'Fresh topic is not empty')
        return {'topic':topic,'watermarks':[[0,0]]*3}
    require(action=='publish' and path is not None,'Unknown native action')
    records = json.loads(Path(path).read_text())
    expected = expected_map(records)
    require(len(expected)==6,'Expected exactly six events per wave')
    initial = offsets()
    for p,(low,high) in enumerate(initial):
        require(low==0 and sorted(o for q,o in expected if q==p)==[high,high+1],
                'Topic changed or wrong wave; no publication attempted')
    delivered, errors = {}, []
    def ack(err,msg):
        if err is not None:
            errors.append(str(err))
        else:
            delivered[msg.key().decode()] = [msg.partition(),msg.offset()]
    producer = Producer({'bootstrap.servers':BOOTSTRAP,'enable.idempotence':True,
                         'acks':'all','message.timeout.ms':15000})
    for (p,o),e in expected.items():
        producer.produce(topic,partition=p,key=e['event_id'].encode(),
                         value=json.dumps(e,sort_keys=True,separators=(',',':')).encode(),on_delivery=ack)
    require(producer.flush(20)==0 and not errors, f'Publication not confirmed: {errors}')
    require(delivered=={e['event_id']:[p,o] for (p,o),e in expected.items()}, 'Acknowledgement coordinate mismatch')
    final=offsets()
    require(final==[[0,high+2] for low,high in initial], 'Unexpected final offsets')
    return {'acknowledgements':delivered,'watermarks':final}


def native_call(action, topic, path=None):
    cmd=[str(ROOT/'.venv-integration/bin/python'),'-m',MODULE,'--native',action,'--topic',topic]
    if path is not None:
        cmd.extend(['--wave-file',str(path)])
    result=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,timeout=100)
    require(result.returncode==0, f'Native Kafka helper failed; no automatic retry:\n{result.stdout}\n{result.stderr}')
    return json.loads(result.stdout)


def positive_progress(query):
    # Retain only actual input batches; empty trigger progress may reuse a batch ID.
    return [{'batch_id':int(p['batchId']),'input_rows':int(p['numInputRows']),
             'duration_ms':dict(p['durationMs']), 'timestamp':p['timestamp']}
            for p in query.recentProgress if int(p['numInputRows'])>0]


def wait_for(query, count, timeout=120):
    deadline=time.monotonic()+timeout
    while True:
        require(query.isActive, f'Stream ended unexpectedly: {query.exception()}')
        progress=positive_progress(query)
        total=sum(p['input_rows'] for p in progress)
        require(total<=count, f'Unexpected input rows: {total}, expected {count}')
        if total==count and (count>0 or query.lastProgress is not None):
            return progress
        require(time.monotonic()<deadline,f'Timed out waiting for {count} input rows, observed {total}; status={query.status}')
        time.sleep(.25)


def self_test():
    records=[r for i in range(3) for r in wave(i)]
    topic='food-scan-live-test'
    expected=expected_map(records)
    require(len(expected)==18 and set(expected)=={(p,o) for p in range(3) for o in range(6)},'Wave shape mismatch')
    rows=[{'partition':p,'offset':o,'topic':topic,'key':e['event_id'],'value':json.dumps(e)} for (p,o),e in expected.items()]
    require(verify_rows(rows,records,topic)==expected,'Positive verification failed')
    for bad in (rows[:-1],rows+[rows[0]], [dict(rows[0],key='wrong')]+rows[1:]):
        try:
            verify_rows(bad,records,topic)
        except RuntimeError:
            continue
        raise RuntimeError('Negative verification unexpectedly passed')
    print('PASS: 18-event wave plan and missing/duplicate/wrong-key rejection')


def main():
    import pyspark
    from pyspark.sql import SparkSession
    require(pyspark.__version__=='4.1.4','Use existing Spark 4.1.4 environment')
    require(not REPORT.exists(),f'Preserve completed report: {REPORT}')
    suffix=uuid4().hex[:12]
    topic='food-scan-live-'+suffix
    run=BASE/('i10_3b_live_'+suffix)
    run.mkdir(parents=True,exist_ok=False)
    print('Pilot directory:',run.relative_to(ROOT),'Topic:',topic,flush=True)
    spark=query=None
    phase_reports=[]
    records=[]
    try:
        native_call('create',topic)
        start=time.perf_counter()
        spark=(SparkSession.builder.appName('FoodFacts-I10.3b').master('local[2]')
               .config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3')
               .config('spark.sql.session.timeZone','UTC').config('spark.sql.streaming.numRecentProgressUpdates','1000')
               .config('spark.sql.streaming.stopTimeout','30000')
               .config('spark.jars.packages',PACKAGE).getOrCreate())
        require(spark.version=='4.1.4','Wrong JVM Spark version')
        spark.sparkContext.setLogLevel('WARN')
        startup=time.perf_counter()-start
        def start_query():
            stream=(spark.readStream.format('kafka').option('kafka.bootstrap.servers',BOOTSTRAP)
                    .option('subscribe',topic).option('startingOffsets',json.dumps({topic:{str(p):0 for p in range(3)}}))
                    .option('failOnDataLoss','true').option('maxOffsetsPerTrigger',6).load()
                    .selectExpr('topic','partition','offset','CAST(key AS STRING) AS key',
                                'CAST(value AS STRING) AS value','timestamp AS kafka_timestamp'))
            return (stream.writeStream.format('parquet').outputMode('append')
                    .option('path',str(run/'raw_events')).option('checkpointLocation',str(run/'checkpoint'))
                    .trigger(processingTime='2 seconds').start())
        def publish(n):
            batch=wave(n)
            path=run/f'wave_{n+1}.json'
            write_json(path,batch)
            t=time.perf_counter()
            ack=native_call('publish',topic,path)
            records.extend(batch)
            write_json(run/f'ack_{n+1}.json',ack)
            print(f'PASS: wave {n+1}, six acknowledged messages; watermarks={ack["watermarks"]}',flush=True)
            return t,ack
        def verify_saved():
            rows=spark.read.parquet(str(run/'raw_events')).select('topic','partition','offset','key','value').limit(len(records)+1).collect()
            return verify_rows(rows,records,topic)
        query=start_query()
        first_id,first_run=str(query.id),str(query.runId)
        wait_for(query,0)
        print('PASS: Spark query active on empty topic before publication',flush=True)
        for n in (0,1):
            require(query.isActive,'Query not active before live wave')
            t,ack=publish(n)
            progress=wait_for(query,6*(n+1))
            phase_reports.append({'wave':n+1,'query_active_during_publish':True,'watermarks':ack['watermarks'],
                                  'publish_to_progress_seconds':time.perf_counter()-t,'cumulative_run_progress':progress})
            print(f'PASS: live query processed {6*(n+1)} total input rows',flush=True)
        query.stop()
        require(not query.isActive,'First query did not stop')
        verify_saved()
        print('PASS: first run stopped; 12 exact records saved',flush=True)
        t,ack=publish(2)
        require(not query.isActive,'Query unexpectedly active during backlog publication')
        stopped_seconds=time.perf_counter()-t
        restart=time.perf_counter()
        query=start_query()
        second_id,second_run=str(query.id),str(query.runId)
        require(second_id==first_id and second_run!=first_run,'Checkpoint identity not preserved')
        progress=wait_for(query,6)
        phase_reports.append({'wave':3,'query_active_during_publish':False,'watermarks':ack['watermarks'],
                              'publish_while_stopped_seconds':stopped_seconds,'restart_to_progress_seconds':time.perf_counter()-restart,
                              'cumulative_run_progress':progress})
        query.stop()
        observed=verify_saved()
        require(len(observed)==18,'Expected 18 verified records')
        print('PASS: same checkpoint/query ID; new run ID; only six new inputs on restart',flush=True)
        report={'experiment':'I10.3b','topic':topic,'spark_version':spark.version,'connector':PACKAGE,
                'spark_startup_seconds':startup,'query_id':first_id,'first_run_id':first_run,'second_run_id':second_run,
                'records_before_restart':12,'new_inputs_after_restart':6,'records_verified':18,
                'partition_counts':dict(Counter(str(p) for p,o in observed)),
                'counts_by_type':dict(Counter(e['event_type'] for e in observed.values())),
                'counts_by_status':dict(Counter(e['status'] for e in observed.values())),
                'phases':phase_reports,'pilot_output':str(run.relative_to(ROOT)),'passed':True,
                'limitations':['Synthetic fixtures, not actual API or Android traffic.',
                    'Controlled query stop/restart in the same Spark session, not JVM crash or broker outage.',
                    'Exact coordinate verification for this pilot; no event-ID deduplication or stateful window aggregation.',
                    'Timing includes client subprocess and polling; not steady-state throughput or individual event latency.']}
        write_json(REPORT,report)
        print(json.dumps(report,indent=2))
        print('SUCCESS: 12 live events and six backlog events verified; checkpoint resumed without duplicate output.')
    except BaseException as exc:
        write_json(run/'failure.json',{'error':str(exc),'phases':phase_reports,'topic':topic})
        raise
    finally:
        if query is not None and query.isActive:
            query.stop()
        if spark is not None:
            spark.stop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--native',choices=['create','publish'])
    parser.add_argument('--topic')
    parser.add_argument('--wave-file')
    args=parser.parse_args()
    if args.native:
        print(json.dumps(native(args.native,args.topic,args.wave_file)))
    elif args.self_test:
        self_test()
    else:
        self_test()
        main()
