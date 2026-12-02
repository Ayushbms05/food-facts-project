"""I10.6b.4: independent, manually paced synthetic waves; use .venv-integration."""
import argparse
import json
import re
from pathlib import Path
from .streaming_worker import atomic_json, latest, BASE, require
from .test_i10_4a_historical_pipeline import plan
from .test_i10_3c1_validate_dedup import publish
from .analytics_db_access import reader_connection, load_snapshot

EXPECTED = [(9,3,0,6,0,6),(19,6,3,10,0,10),(28,6,3,19,10,9)]
KEYS = ('received','rejected','duplicates','history_count','finalized_events','pending_events')

def check_meta(obj, wave):
    require(tuple(obj['snapshot']['metadata'][k] for k in KEYS)==EXPECTED[wave-1], 'Unexpected cumulative counts')

def check_revision(run,topic,wave):
    count,_=latest(run,topic)
    require(count>=wave, f'Wait for worker revision {wave:06d} before continuing')
    obj=json.loads((run/f'snapshot_{wave:06d}.json').read_text()); check_meta(obj,wave)
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        require(load_snapshot(conn,obj['snapshot']['metadata']['run_id'])==obj['snapshot'],'Database readback mismatch')
    return obj

def prepare(run,topic):
    require(latest(run,topic)[0]==0 and not list(run.glob('wave_*.json')), 'Use a fresh initialized worker directory')
    _,waves=plan()
    for i,w in enumerate(waves,1): atomic_json(run/f'wave_{i}.json',w)
    print('PASS: independent three-wave fixture prepared; send wave 1 before starting worker.')

def send(run,topic,wave):
    # Exclusive one-shot intent: never blindly retry after uncertain Kafka delivery.
    path=run/f'wave_{wave}.json'; ack=run/f'independent_ack_{wave}.json'
    require(path.is_file() and not ack.exists(),'Missing fixture or wave already acknowledged')
    if wave>1:
        require((run/f'independent_ack_{wave-1}.json').is_file(),'Previous wave not acknowledged')
        check_revision(run,topic,wave-1)
    require(latest(run,topic)[0]==wave-1,'Unexpected revision count; use isolated topic')
    atomic_json(run/f'independent_intent_{wave}.json',{'wave':wave,'topic':topic})
    result=publish(topic,path)
    require(result['acknowledged']==len(json.loads(path.read_text())),'Unexpected ack count')
    atomic_json(ack,result)
    print('PASS:',json.dumps({'wave':wave,**result}),flush=True)

def verify(run,topic):
    require(latest(run,topic)[0]==3,'Expected exactly three revisions')
    for wave in range(1,4):
        ack=json.loads((run/f'independent_ack_{wave}.json').read_text())
        require(ack['acknowledged']==[9,10,9][wave-1],'Unexpected acknowledgements')
        check_revision(run,topic,wave)
    cycles=[json.loads(p.read_text()) for p in run.glob('cycle_*.json')]
    final=check_revision(run,topic,3)['snapshot']['metadata']['run_id']
    require(any(c['metadata']['run_id']==final and not c['changed'] and not c['publication']['inserted'] and c['validation']['input_rows']==0 for c in cycles),'Wait for a no-input cycle after revision 3')
    print('SUCCESS: independent waves, three exact database revisions, final no-input cycle verified.')

def self_test():
    from .test_i10_3c1_validate_dedup import classify
    from .streaming_worker import decisions, expected_windows, snapshot_for
    _,waves=plan(); rows=[]; prev=None; topic='food-scan-live-123456abcdef'
    for i,w in enumerate(waves,1):
        for r in w:
            reason,e,eid,ts=classify(bytes.fromhex(r['key_hex']),bytes.fromhex(r['value_hex']))
            rows.append(dict(topic=topic,partition=r['partition'],offset=r['offset'],reason=reason,event_json=e,event_id=eid,event_time_text=ts))
        records,offsets,events=decisions(rows,topic)
        keys=('window_start_epoch','window_end_epoch','origin','event_type','status','event_count')
        windows=[dict(zip(keys,(*k,v))) for k,v in expected_windows(events).items()]
        obj,changed=snapshot_for(topic,i,records,offsets,events,windows,prev)
        require(changed,'Missing revision'); check_meta(obj,i); prev=obj
    print('PASS: independent wave fixture counts and cumulative snapshot oracle')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--run-id'); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true'); g.add_argument('--prepare',action='store_true'); g.add_argument('--wave',type=int,choices=(1,2,3)); g.add_argument('--verify',action='store_true'); a=p.parse_args()
    if a.self_test: self_test()
    else:
        require(a.run_id is not None and re.fullmatch('[0-9a-f]{12}',a.run_id),'Use a valid worker ID')
        run=BASE/('i10_6b_worker_'+a.run_id); topic='food-scan-live-'+a.run_id
        require(json.loads((run/'manifest.json').read_text())==dict(topic=topic,version=1),'Worker manifest mismatch')
        if a.prepare: prepare(run,topic)
        elif a.wave: send(run,topic,a.wave)
        else: verify(run,topic)
