"""I10.3c1: two staged streaming queries, strict validation and stateful dedup.
Use isolated synthetic Kafka topic; no modifications to serving infrastructure.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import time
from datetime import datetime, timezone
from uuid import uuid4
from .scan_event_schema import fixtures, validate_event
from .test_i10_3b_live_stream import ROOT, BASE, PACKAGE, BOOTSTRAP, require, write_json, native_call

REPORT = BASE / 'i10_3c1_validate_dedup_report.json'
MODULE = 'src.streaming.test_i10_3c1_validate_dedup'


def canonical(event):
    return json.dumps(event, sort_keys=True, separators=(',', ':'), allow_nan=False)


def unique_object(pairs):
    result = {}
    for k,v in pairs:
        if k in result:
            raise ValueError('Duplicate JSON field')
        result[k] = v
    return result


def reject_constant(_):
    raise ValueError('Nonstandard JSON constant')


def classify(key, value):
    """Return reason, canonical validated JSON, ID, event-time text; never retain invalid payload."""
    if value is None or len(value)>8192:
        return ('invalid_payload_size', None, None, None)
    try:
        event = json.loads(bytes(value).decode('utf-8', errors='strict'),
                           object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        return ('invalid_json', None, None, None)
    try:
        validate_event(event)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return ('invalid_schema', None, None, None)
    if key is None or bytes(key) != event['event_id'].encode():
        return ('key_mismatch', None, None, None)
    return ('valid', canonical(event), event['event_id'], event['event_time'])


def plan():
    events = fixtures()[:10]
    # All event times identical deliberately: no expiry or late-event confound.
    anchor = datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
    for event in events:
        event['event_time'] = anchor
        validate_event(event)
    def good(e):
        return (e['event_id'].encode(), canonical(e).encode(), 'valid', e)
    def bad(e, changes):
        return (e['event_id'].encode(), canonical(e|changes).encode(), 'invalid_schema', None)
    waves = [
        [good(e) for e in events[:6]] + [
            (b'bad', b'{broken', 'invalid_json', None),
            bad(events[0], {'gtin14':'00000105000012'}),
            bad(events[0], {'unexpected_field':'synthetic-only'})],
        [good(e) for e in events[6:]] + [good(events[i]) for i in (0,1,4)] + [
            (b'wrong-key', canonical(events[0]).encode(), 'key_mismatch', None),
            bad(events[8], {'predicted_nova':5}),
            (b'bad', b'\xff', 'invalid_json', None)]
    ]
    out=[]; offsets=[0,0,0]; index=0
    for wave in waves:
        records=[]
        for key,value,reason,event in wave:
            p=index%3; index+=1
            records.append(dict(partition=p,offset=offsets[p],key_hex=key.hex(),value_hex=value.hex(),reason=reason,event=event))
            offsets[p]+=1
        out.append(records)
    return out


def verify_validation(rows, records, topic):
    expected={(r['partition'],r['offset']):r for r in records}
    require(len(expected)==len(records),'Duplicate fixture coordinates')
    seen=set(); counts=Counter()
    for row in rows:
        coord=(row['partition'],row['offset'])
        require(row['topic']==topic and coord in expected and coord not in seen,'Unexpected or repeated validation coordinate')
        seen.add(coord); r=expected[coord]; event=r['event']; counts[row['reason']]+=1
        require(row['reason']==r['reason'],'Incorrect validation reason')
        require(row['event_json']==(canonical(event) if event else None),'Validation payload mismatch')
        require(row['event_id']==(event['event_id'] if event else None),'Validation ID mismatch')
        require(row['event_time_text']==(event['event_time'] if event else None),'Validation timestamp mismatch')
    require(seen==set(expected),'Missing validation coordinates')
    return dict(counts)


def verify_dedup(rows, records):
    expected={r['event']['event_id']:canonical(r['event']) for r in records if r['event'] is not None}
    actual={}
    for row in rows:
        eid=row['event_id']
        require(eid not in actual and eid in expected,'Duplicate or unexpected dedup output ID')
        require(row['event_json']==expected[eid],'Deduplicated payload mismatch')
        actual[eid]=row['event_json']
    require(actual==expected,'Missing deduplicated records')
    return actual


def self_test():
    waves=plan(); all_records=sum(waves,[])
    require([len(w) for w in waves]==[9,10],'Wrong fixture waves')
    rows=[]
    for r in all_records:
        reason,event_json,eid,ts=classify(bytes.fromhex(r['key_hex']),bytes.fromhex(r['value_hex']))
        require(reason==r['reason'],'Fixture validation mismatch')
        rows.append(dict(topic='test',partition=r['partition'],offset=r['offset'],reason=reason,event_json=event_json,event_id=eid,event_time_text=ts))
    counts=verify_validation(rows,all_records,'test')
    require(counts=={'valid':13,'invalid_json':2,'invalid_schema':3,'key_mismatch':1},'Wrong fixture counts')
    unique={r['event_id']:r for r in rows if r['reason']=='valid'}
    require(len(verify_dedup(list(unique.values()),all_records))==10,'Wrong unique count')
    require(classify(None,b'x'*8193)[0]=='invalid_payload_size','Size guard failed')
    require(classify(b'x',b'{"a":1,"a":2}')[0]=='invalid_json','Duplicate field guard failed')
    for bad in (rows[:-1],rows+[rows[0]], [dict(rows[0],reason='invalid_schema')]+rows[1:]):
        try: verify_validation(bad,all_records,'test')
        except RuntimeError: pass
        else: raise RuntimeError('Negative validation verification failed')
    for bad in (list(unique.values())[:-1],list(unique.values())+[next(iter(unique.values()))]):
        try: verify_dedup(bad,all_records)
        except RuntimeError: pass
        else: raise RuntimeError('Negative dedup verification failed')
    print('PASS: 19-record plan, strict validator, 10 unique events and negative verification checks')


def publish(topic, path):
    """Only invoked by native Python subprocess; publish synthetic raw fixtures once."""
    import re
    from confluent_kafka import Consumer, Producer, TopicPartition, KafkaException
    require(re.fullmatch(r'food-scan-live-[0-9a-f]{12}',topic),'Only fresh pilot topics allowed')
    records=json.loads(Path(path).read_text())
    require(len(records) in (9,10),'Unexpected wave length')
    for r in records:
        require(classify(bytes.fromhex(r['key_hex']),bytes.fromhex(r['value_hex']))[0]==r['reason'],'Bad fixture')
    def offsets():
        deadline=time.monotonic()+30
        while True:
            c=Consumer({'bootstrap.servers':BOOTSTRAP,'group.id':'validate-check-'+uuid4().hex,
                        'enable.auto.commit':False,'enable.auto.offset.store':False,'allow.auto.create.topics':False})
            try:
                meta=c.list_topics(topic=topic,timeout=5).topics.get(topic)
                if meta is not None and meta.error is not None: raise KafkaException(meta.error)
                if meta is not None and set(meta.partitions)=={0,1,2}:
                    for p in meta.partitions.values():
                        if p.error is not None: raise KafkaException(p.error)
                        require(len(p.replicas)==1,'Wrong replica count')
                    if all(p.leader>=0 and p.leader in p.isrs for p in meta.partitions.values()):
                        return [list(c.get_watermark_offsets(TopicPartition(topic,p),timeout=5,cached=False)) for p in range(3)]
            except KafkaException as exc:
                if not exc.args or exc.args[0].code() not in (3,5,6,7,-185): raise
            finally: c.close()
            require(time.monotonic()<deadline,'Watermark readiness timed out')
            time.sleep(.5)
    before=offsets(); expected_after=[]
    for p,(low,high) in enumerate(before):
        expected_offsets=sorted(r['offset'] for r in records if r['partition']==p)
        require(low==0 and expected_offsets==list(range(high,high+len(expected_offsets))),'Topic changed; no publication attempted')
        expected_after.append([0,high+len(expected_offsets)])
    producer=Producer({'bootstrap.servers':BOOTSTRAP,'enable.idempotence':True,'acks':'all','message.timeout.ms':15000})
    delivered=[]; errors=[]
    def callback(r):
        def ack(err,msg):
            if err is not None: errors.append(str(err))
            else: delivered.append((r['partition'],r['offset'],msg.partition(),msg.offset()))
        return ack
    for r in records:
        producer.produce(topic,partition=r['partition'],key=bytes.fromhex(r['key_hex']),value=bytes.fromhex(r['value_hex']),on_delivery=callback(r))
    require(producer.flush(20)==0 and not errors,f'Unconfirmed publication: {errors}')
    require(sorted(delivered)==sorted((r['partition'],r['offset'],r['partition'],r['offset']) for r in records),'Ack coordinate mismatch')
    after=offsets(); require(after==expected_after,'Unexpected final watermarks')
    return {'acknowledged':len(delivered),'watermarks':after}


def main():
    import pyspark
    from pyspark.sql import SparkSession, functions as F, types as T
    require(pyspark.__version__=='4.1.4','Use existing Spark 4.1.4')
    require(not REPORT.exists(),f'Preserve prior success report: {REPORT}')
    suffix=uuid4().hex[:12]; topic='food-scan-live-'+suffix
    run=BASE/('i10_3c1_validate_dedup_'+suffix); run.mkdir(parents=True,exist_ok=False)
    print('Pilot directory:',run.relative_to(ROOT),'Topic:',topic,flush=True)
    waves=plan(); spark=query=None; phases=[]; ids={}; run_ids={}
    try:
        native_call('create',topic)
        spark=(SparkSession.builder.appName('FoodFacts-I10.3c1').master('local[2]')
               .config('spark.driver.memory','2g').config('spark.sql.shuffle.partitions','3')
               .config('spark.sql.session.timeZone','UTC').config('spark.sql.adaptive.enabled','false')
               .config('spark.sql.streaming.numRecentProgressUpdates','1000')
               .config('spark.jars.packages',PACKAGE).getOrCreate())
        require(spark.version=='4.1.4','Unexpected JVM Spark version')
        spark.sparkContext.setLogLevel('WARN')
        decision_type=T.StructType([T.StructField(n,T.StringType(),True) for n in ('reason','event_json','event_id','event_time_text')])
        validate_udf=F.udf(classify,decision_type)
        def run_query(df, name, expected_inputs):
            nonlocal query
            query=(df.writeStream.format('parquet').outputMode('append')
                   .option('path',str(run/name)).option('checkpointLocation',str(run/(name+'_checkpoint')))
                   .trigger(availableNow=True).start())
            qid,rid=str(query.id),str(query.runId)
            if name in ids:
                require(qid==ids[name] and rid!=run_ids[name],f'{name} checkpoint identity mismatch')
            ids[name]=qid; run_ids[name]=rid
            require(query.awaitTermination(180),f'{name} did not finish within wait budget')
            progress=list(query.recentProgress)
            total=sum(int(p['numInputRows']) for p in progress)
            if expected_inputs is not None:
                require(total==expected_inputs,f'{name} observed {total} inputs, expected {expected_inputs}')
            return {'query_id':qid,'run_id':rid,'input_rows':total,
                    'batches':[{'batch_id':p['batchId'],'input_rows':p['numInputRows'],'event_time':p.get('eventTime',{}),
                                'state_operators':p.get('stateOperators',[]),'duration_ms':p.get('durationMs',{})} for p in progress]}
        records=[]
        for i,wave in enumerate(waves,1):
            path=run/f'wave_{i}.json'; write_json(path,wave)
            command=[str(ROOT/'.venv-integration/bin/python'),'-m',MODULE,'--publish',str(path),'--topic',topic]
            result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=100)
            require(result.returncode==0,'Native publisher failed; no automatic retry:\n'+result.stdout+'\n'+result.stderr)
            ack=json.loads(result.stdout); write_json(run/f'ack_{i}.json',ack)
            require(ack['acknowledged']==len(wave),'Ack count mismatch')
            records+=wave
            stream=(spark.readStream.format('kafka').option('kafka.bootstrap.servers',BOOTSTRAP)
                    .option('subscribe',topic).option('startingOffsets',json.dumps({topic:{str(p):0 for p in range(3)}}))
                    .option('failOnDataLoss','true').load())
            validated=stream.select('topic','partition','offset',validate_udf('key','value').alias('d')).select('topic','partition','offset','d.*')
            vp=run_query(validated,'validated',len(wave))
            saved=spark.read.parquet(str(run/'validated'))
            counts=verify_validation(saved.limit(len(records)+1).collect(),records,topic)
            print(f'PASS: wave {i} validation; cumulative counts={counts}',flush=True)
            # Separate query/sink/checkpoint: stateful dedup consumes the append-only decision files.
            incoming=spark.readStream.schema(saved.schema).parquet(str(run/'validated'))
            clean=(incoming.filter(F.col('reason')=='valid').select('event_id','event_json',F.to_timestamp('event_time_text',"yyyy-MM-dd'T'HH:mm:ss.SSSX").alias('event_ts'))
                   .withWatermark('event_ts','2 minutes').dropDuplicatesWithinWatermark(['event_id']))
            # Parquet predicate pushdown can affect reported source row counts. Verify output instead.
            dp=run_query(clean,'deduplicated',None)
            output=spark.read.parquet(str(run/'deduplicated'))
            require(output.filter(F.col('event_ts').isNull() | (F.date_format('event_ts', "yyyy-MM-dd'T'HH:mm:ss.SSS'Z'") != F.get_json_object('event_json','$.event_time'))).count()==0,'Invalid dedup timestamp')
            unique=verify_dedup(output.limit(len(records)+1).collect(),records)
            require(len(unique)==(6 if i==1 else 10),'Unexpected cumulative unique count')
            phases.append({'wave':i,'ack':ack,'validation_counts':counts,'unique_events':len(unique),'validation_progress':vp,'dedup_progress':dp})
            print(f'PASS: wave {i} unique events={len(unique)}; duplicate deliveries removed={counts["valid"]-len(unique)}',flush=True)
        report={'experiment':'I10.3c1','topic':topic,'spark_version':spark.version,'connector':PACKAGE,
                'records_received':len(records),'validation_counts':counts,'unique_events':len(unique),
                'duplicate_deliveries_removed':counts['valid']-len(unique),'watermark_delay':'2 minutes',
                'phases':phases,'pilot_output':str(run.relative_to(ROOT)),'passed':True,
                'limitations':['Two bounded AvailableNow queries restarted with their own checkpoints; live arrival already tested in I10.3b.',
                    'Exact repeat payloads within one event-time instant; conflicting IDs, late arrivals, watermark expiry and window aggregation not tested.',
                    'Synthetic fixtures only; strict Python UDF not benchmarked. Rejected records retain coordinates and reason, not payload.',
                    'No production exactly-once guarantee, no changes to serving backend.']}
        write_json(REPORT,report); print(json.dumps(report,indent=2))
        print('SUCCESS: 19 received, six rejected, three duplicate deliveries removed, ten unique events verified.')
    except BaseException as exc:
        write_json(run/'failure.json',{'error':str(exc),'topic':topic,'phases':phases}); raise
    finally:
        if query is not None and query.isActive: query.stop()
        if spark is not None: spark.stop()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test',action='store_true'); parser.add_argument('--publish'); parser.add_argument('--topic')
    args=parser.parse_args()
    if args.publish: print(json.dumps(publish(args.topic,args.publish)))
    elif args.self_test: self_test()
    else: self_test(); main()
