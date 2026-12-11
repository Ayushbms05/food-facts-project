"""Bounded fixture-only cycle: Spark history -> aggregate -> transactional DB."""
import json
import re
import subprocess
from .mobile_stream_history import TOPIC_PATTERN, publish as history_publish
from .mobile_stream_aggregation import aggregate_revision
from .mobile_stream_db import validate, require


class PlannedStop(RuntimeError):
    """A deliberate stage-boundary interruption, not a process crash."""


def check_topic(topic):
    require(isinstance(topic,str) and re.fullmatch(TOPIC_PATTERN,topic),'Fixture topic required')


def cycle(topic, drain, history, aggregate, database, fault=None):
    """Dependencies own checkpoint and transaction lifetimes; rerun from source."""
    check_topic(topic)
    require(fault in (None,'after_history','after_database'),'Unknown fault')
    new_input=drain()
    meta,changed=history()
    if fault=='after_history': raise PlannedStop('after_history')
    snapshots=aggregate(meta['revision'])
    require(len(snapshots)==meta['revision'],'Incomplete history export')
    for rev,s in enumerate(snapshots,1):
        require(s['topic']==topic and s['history_revision']==rev,'Snapshot identity mismatch')
        validate(s)
    require(snapshots[-1]['history_sha256']==meta['history_sha256'],'Latest history mismatch')
    inserted=database(snapshots)
    if fault=='after_database': raise PlannedStop('after_database')
    return dict(new_input=new_input,history_revision=meta['revision'],history_changed=changed,inserted=inserted)


def db_request(native, root, topic, snapshots=None):
    check_topic(topic)
    cmd=[str(native),'-m','src.streaming.test_p2_2f_mobile_cycle','--db',topic]
    payload=dict(snapshots=snapshots)
    return json.loads(subprocess.check_output(cmd,cwd=root,input=json.dumps(payload),text=True,timeout=90))


def db_operation(conn, topic, snapshots):
    """No raw event storage; caller commits the entire publication transaction."""
    from .mobile_stream_db import publish, read, provision
    check_topic(topic)
    if snapshots is not None:
        require(isinstance(snapshots,list) and 1<=len(snapshots)<=10000,'Invalid snapshot sequence')
        for rev,s in enumerate(snapshots,1):
            require(s['topic']==topic and s['history_revision']==rev,'Snapshot sequence mismatch')
            validate(s)
        provision(conn)
        existing=conn.execute('SELECT revision FROM analytics_v2_fixture.snapshots WHERE topic=%s ORDER BY revision',(topic,)).fetchall()
        require(existing==[(i,) for i in range(1,len(existing)+1)] and len(existing)<=len(snapshots),'Database revision sequence invalid')
        inserted=sum(publish(conn,s) for s in snapshots)
    else:
        inserted=0
    revisions=conn.execute('SELECT revision FROM analytics_v2_fixture.snapshots WHERE topic=%s ORDER BY revision',(topic,)).fetchall()
    require(len(revisions)<=10000 and revisions==[(i,) for i in range(1,len(revisions)+1)],'Database revision sequence invalid')
    result=[]
    for (rev,) in revisions:
        s=read(conn,topic,rev)
        result.append(dict(revision=rev,sha256=validate(s),rows=len(s['rows']),totals=s['totals']))
    if snapshots is not None:
        require(len(result)==len(snapshots) and all(x['sha256']==validate(s) for x,s in zip(result,snapshots)),'Database reconciliation failed')
    return dict(inserted=inserted,revisions=result)
