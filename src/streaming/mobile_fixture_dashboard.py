"""IngrediScope V2 fixture-only Streamlit analytics; no real mobile activity."""
from collections import Counter, defaultdict
from src.streaming.mobile_stream_db import validate, CATEGORIES
from src.streaming.mobile_fixture_reader import connection, list_latest, load_latest


def view_model(s):
    validate(s)
    counts=defaultdict(Counter); windows=defaultdict(Counter)
    for row in s['rows']:
        m,c,n=row['metric'],row['category'],row['count']
        counts[m][c]+=n
        if m=='event_type': windows[row['window_start_utc']][c]+=n
    t=dict(s['totals'])
    def rate(n,d): return 100*n/d if d else None
    return dict(topic=s['topic'],revision=s['history_revision'],totals=t,
        lookup_rate=rate(t['found'],t['lookups']),completion_rate=rate(t['predicted'],t['predictions']),
        counts={m:{c:counts[m][c] for c in sorted(cs)} for m,cs in CATEGORIES.items()},
        windows=[dict(window=w,lookups=v['barcode_scan'],predictions=v['nova_prediction']) for w,v in sorted(windows.items())])


def render():
    import streamlit as st
    import pandas as pd
    st.set_page_config(page_title='IngrediScope | V2 Analytics',page_icon='🌿',layout='wide')
    st.markdown('''<style>
    .block-container, [data-testid="stMainBlockContainer"] {max-width:1320px;padding-top:4.75rem;padding-bottom:2rem;}
    [data-testid="stMetric"] {border:1px solid rgba(128,128,128,.25);border-radius:14px;padding:1rem;}
    </style>''',unsafe_allow_html=True)
    st.caption('INGREDISCOPE  /  BDA LAB  /  V2')
    st.title('Application analytics')
    st.caption('Kafka → Spark → Parquet → PostgreSQL')
    st.info('Development fixtures only. No actual mobile activity is shown. Counts describe application requests, not individual people or food consumption.')
    try:
        with connection() as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
            topics=list_latest(conn)
            if not topics:
                st.warning('No verified fixture snapshots have been published.');return
            known='food-mobile-test-p22a-052765c621fb'
            options=list(topics)
            with st.sidebar:
                st.header('Data source')
                topic=st.selectbox('Fixture topic',options,index=options.index(known) if known in options else 0)
                st.button('Refresh snapshot')
                st.caption('Latest committed revision only. No cross-revision or cross-topic sums.')
            s=load_latest(conn,topic)
        v=view_model(s)
    except Exception:
        st.error('Unable to load or verify the fixture snapshot. Check the local PostgreSQL service and run reader verification. No unverified data is displayed.')
        return
    t=v['totals']; pct=lambda n: '—' if n is None else f'{n:.1f}%'
    st.caption(f"Verified revision {v['revision']} · UTC five-minute windows · Read-only database")
    cols=st.columns(4)
    for col,label,value,help_text in zip(cols,['Unique requests','Catalogue lookup success','Prediction completion','OCR requests'],[t['requests'],pct(v['lookup_rate']),pct(v['completion_rate']),t['ocr']],['Deduplicated application requests',f"{t['found']} found / {t['lookups']} lookup requests",f"{t['predicted']} predicted / {t['predictions']} prediction requests; not model accuracy",'Prediction requests using reviewed OCR input']):
        col.metric(label,value,help=help_text)
    st.subheader('Request activity')
    if v['windows']:
        df=pd.DataFrame(v['windows']).rename(columns={'window':'Window start (UTC)','lookups':'Barcode lookups','predictions':'NOVA predictions'})
        st.bar_chart(df,x='Window start (UTC)',y=['Barcode lookups','NOVA predictions'],stack=False)
        st.caption('Only observed windows are shown; gaps are not inferred as zero traffic.')
    else: st.caption('No request windows in this verified snapshot.')
    def chart(column,title,metric):
        with column:
            st.subheader(title)
            data=v['counts'][metric]
            frame=pd.DataFrame({'Category':[str(k).replace('_',' ').title() for k in data],'Requests':list(data.values())})
            st.bar_chart(frame,x='Category',y='Requests')
    a,b=st.columns(2)
    chart(a,'Catalogue outcomes','lookup_status');chart(b,'Prediction outcomes','prediction_status')
    a,b=st.columns(2)
    chart(a,'Recorded NOVA groups','recorded_nova');chart(b,'Predicted NOVA groups','predicted_nova')
    st.caption('Recorded catalogue labels and model predictions are separate populations. NOVA is a processing classification, not a health score.')
    a,b=st.columns(2)
    chart(a,'Prediction input sources','input_source')
    with b:
        st.subheader('Snapshot integrity')
        st.write('Schema, aggregate reconciliation and stored fingerprint verified.')
        st.write(f"Latest revision: {v['revision']}")
        st.caption('This is a verified stored snapshot, not a live broker-health monitor.')
    with st.expander('Aggregate window records'):
        st.dataframe(pd.DataFrame(s['rows'],columns=['window_start_utc','metric','category','count']),hide_index=True)
    st.caption('Local fixture preview • production retention, privacy suppression and real telemetry are not enabled.')


if __name__=='__main__': render()
