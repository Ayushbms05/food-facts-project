"""Bounded, fixture-only immutable V2 history revisions in Parquet."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from .mobile_event_schema import validate_mobile_event
from .mobile_stream_validation import canonical
from .mobile_stream_dedup import deduplicate, reconcile, MAX_ROWS

TOPIC_PATTERN = r'food-mobile-test-p22a-[0-9a-f]{12}'
METRICS = {'received','rejected','valid','unique','duplicates'}


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def sorted_rows(rows):
    return sorted(rows, key=lambda r:(r['partition'],r['offset']))


def manifest(topic, revision, rows, ids, metrics):
    if not re.fullmatch(TOPIC_PATTERN, topic) or type(revision) is not int or revision < 1:
        raise RuntimeError('Fixture topic/revision required')
    if reconcile(rows, topic) != (ids, metrics):
        raise RuntimeError('Input reconciliation failed')
    offsets = [sum(r['partition']==p for r in rows) for p in range(3)]
    return dict(version=1, topic=topic, revision=revision, offsets=offsets,
                metrics=metrics, source_sha256=digest(sorted_rows(rows)), history_sha256=digest(ids))


def verify_manifest(meta, topic, revision, ids):
    keys = {'version','topic','revision','offsets','metrics','source_sha256','history_sha256'}
    if set(meta)!=keys or type(meta['version']) is not int or meta['version']!=1 or meta['topic']!=topic or type(meta['revision']) is not int or meta['revision']!=revision:
        raise RuntimeError('History manifest identity mismatch')
    m=meta['metrics']; offsets=meta['offsets']
    if (set(m)!=METRICS or any(type(v) is not int or v<0 for v in m.values()) or
        not isinstance(offsets,list) or len(offsets)!=3 or any(type(v) is not int or v<0 for v in offsets) or
        sum(offsets)!=m['received'] or m['received']>MAX_ROWS or m['received']!=m['rejected']+m['valid'] or
        m['valid']!=m['unique']+m['duplicates'] or m['unique']!=len(ids) or
        not re.fullmatch(r'[0-9a-f]{64}',meta['source_sha256']) or meta['history_sha256']!=digest(ids)):
        raise RuntimeError('History manifest integrity mismatch')
    for eid,text in ids.items():
        event=validate_mobile_event(json.loads(text))
        if eid!=event['event_id'] or text!=canonical(event): raise RuntimeError('Invalid history event')


def verify_prefix(old, old_ids, rows, ids):
    offsets=old['offsets']
    prefix=[r for r in rows if r['offset']<offsets[r['partition']]]
    if len(prefix)!=old['metrics']['received'] or digest(sorted_rows(prefix))!=old['source_sha256'] or not old_ids.items()<=ids.items():
        raise RuntimeError('Previously published input or history changed')


def schema():
    from pyspark.sql import types as T
    fields=[('schema_version',T.IntegerType()),('event_id',T.StringType()),('event_time',T.StringType()),
            ('origin',T.StringType()),('event_type',T.StringType()),('gtin14',T.StringType()),
            ('status',T.StringType()),('recorded_nova',T.IntegerType()),('predicted_nova',T.IntegerType()),('input_source',T.StringType())]
    return T.StructType([T.StructField(n,t,True) for n,t in fields])


def read_revision(spark, path, topic, revision):
    meta=json.loads((path/'manifest.json').read_text())
    df=spark.read.parquet(str(path/'events'))
    if df.schema.simpleString()!=schema().simpleString(): raise RuntimeError('History schema mismatch')
    rows=df.limit(MAX_ROWS+1).collect()
    if len(rows)>MAX_ROWS: raise RuntimeError('History cap exceeded')
    ids={}
    for row in rows:
        e=validate_mobile_event(row.asDict()); eid=e['event_id']
        if eid in ids: raise RuntimeError('Duplicate in stored history')
        ids[eid]=canonical(e)
    verify_manifest(meta,topic,revision,ids)
    return meta,ids


def publish(spark, frame, topic, directory):
    """Single-writer fixture snapshots. Each revision is a full bounded history."""
    if not re.fullmatch(TOPIC_PATTERN,topic): raise RuntimeError('Real-topic history disabled')
    directory=Path(directory)
    if directory.is_symlink() or not directory.is_dir(): raise RuntimeError('Expected existing history directory')
    with (directory/'history.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids,metrics=deduplicate(frame,topic)
        rows=[r.asDict() for r in frame.limit(MAX_ROWS+1).collect()]
        paths=sorted(directory.glob('revision_*')); prior=None
        for i,p in enumerate(paths,1):
            if p.name!=f'revision_{i:06d}' or p.is_symlink() or not p.is_dir(): raise RuntimeError('History revision sequence invalid')
            old,old_ids=read_revision(spark,p,topic,i)
            verify_prefix(old,old_ids,rows,ids)
            if prior and (not prior[1].items()<=old_ids.items() or any(a>b for a,b in zip(prior[0]['offsets'],old['offsets']))):
                raise RuntimeError('Stored history is not cumulative')
            prior=(old,old_ids)
        if prior and prior[0]['source_sha256']==digest(sorted_rows(rows)):
            if manifest(topic,len(paths),rows,ids,metrics)!=prior[0]: raise RuntimeError('No-input revision mismatch')
            return prior[0],False
        rev=len(paths)+1; meta=manifest(topic,rev,rows,ids,metrics)
        dest=directory/f'revision_{rev:06d}'
        stage=Path(tempfile.mkdtemp(prefix='.pending-',dir=directory))
        try:
            spark.createDataFrame([json.loads(ids[e]) for e in sorted(ids)],schema()).write.mode('errorifexists').parquet(str(stage/'events'))
            with (stage/'manifest.json').open('x') as out:
                json.dump(meta,out,sort_keys=True,indent=2); out.write('\n'); out.flush(); os.fsync(out.fileno())
            if read_revision(spark,stage,topic,rev)!=(meta,ids): raise RuntimeError('Staged history readback mismatch')
            if dest.exists() or dest.is_symlink(): raise RuntimeError('Refusing history overwrite')
            stage.rename(dest)
        finally:
            if stage.exists(): shutil.rmtree(stage)
        return meta,True
