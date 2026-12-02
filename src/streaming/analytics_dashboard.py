"""Food Facts local Streamlit analytics dashboard; reads immutable synthetic snapshots."""
from collections import Counter
from datetime import datetime, timezone


def dashboard_data(snapshot):
    """Pure view model; recorded and predicted label populations remain distinct."""
    m=snapshot['metadata']; t=snapshot['tables']
    status={k:Counter() for k in ('barcode_scan','nova_prediction')}
    for origin,kind,outcome,n in t['status_counts']:
        status[kind][outcome]+=n
    nova={k:Counter() for k in ('recorded','predicted')}
    for origin,source,group,n in t['nova_counts']:
        nova[source][group]+=n
    minutes={}
    for start,end,origin,kind,outcome,n in t['minute_counts']:
        minute=minutes.setdefault(start,Counter()); minute[kind]+=n
    return dict(meta=m, scans=sum(status['barcode_scan'].values()), predictions=sum(status['nova_prediction'].values()),
        found=status['barcode_scan']['found'], predicted=status['nova_prediction']['predicted'], status=status,nova=nova,
        products=sorted([(gtin,n) for origin,gtin,n in t['product_counts']],key=lambda x:(-x[1],x[0])),
        minutes=[(datetime.fromtimestamp(k,timezone.utc).strftime('%Y-%m-%d %H:%M'),v['barcode_scan'],v['nova_prediction']) for k,v in sorted(minutes.items())])


from html import escape

CSS = '''<style>
:root {--ff-bg:#0d1420;--ff-panel:#141e2c;--ff-border:#28374a;--ff-text:#e8eef6;--ff-muted:#a6b5c8;--ff-blue:#55b9f1;--ff-green:#59d2ae;}
.stApp {background:var(--ff-bg);color:var(--ff-text);}
[data-testid="stHeader"] {background:var(--ff-bg);}
[data-testid="stSidebar"] {background:#101925;border-right:1px solid var(--ff-border);}
[data-testid="stSidebar"] * {color:var(--ff-text);}
/* Keep content below Streamlit's fixed header; retain the native toolbar. */
.block-container, [data-testid="stMainBlockContainer"] {max-width:1480px;padding-top:4.75rem;padding-bottom:2rem;}
.ff-eyebrow {font-size:.72rem;letter-spacing:.13em;text-transform:uppercase;color:var(--ff-blue);font-weight:700;}
.ff-header {display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;flex-wrap:wrap;margin:0 0 1.15rem;}
.ff-header h1 {font-size:clamp(1.65rem,3vw,2.45rem);line-height:1.15;letter-spacing:-.035em;margin:.35rem 0 .45rem;color:var(--ff-text);padding:0;}
.ff-sub {color:var(--ff-muted);font-size:.88rem;line-height:1.45;}
.ff-tag {border:1px solid var(--ff-border);background:#172437;color:#b8d8f4;border-radius:999px;padding:.35rem .7rem;font-size:.75rem;white-space:nowrap;}
.ff-grid {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:0 0 14px;}
.ff-kpi {display:flex;align-items:center;gap:12px;background:var(--ff-panel);border:1px solid var(--ff-border);border-radius:13px;padding:14px 16px;min-height:92px;box-sizing:border-box;}
.ff-icon {width:37px;height:37px;flex:0 0 37px;display:grid;place-items:center;border-radius:10px;background:#20364d;color:var(--ff-blue);font-size:20px;}
.ff-kpi-label {color:var(--ff-muted);font-size:.78rem;line-height:1.25;}
.ff-kpi-value {font-size:1.8rem;font-weight:750;line-height:1.15;color:var(--ff-text);font-variant-numeric:tabular-nums;margin-top:4px;}
.ff-recon {padding:11px 15px;background:#132336;border:1px solid #2a425a;border-radius:10px;margin:0 0 14px;font-size:.83rem;color:#c5d9ed;line-height:1.5;}
.ff-panels {display:grid;grid-template-columns:1.25fr 1fr;gap:14px;margin-bottom:12px;align-items:stretch;}
.ff-panel {background:var(--ff-panel);border:1px solid var(--ff-border);border-radius:14px;padding:20px;min-width:0;}
.ff-panel h2 {font-size:1.12rem;margin:0 0 4px;padding:0;color:var(--ff-text);letter-spacing:-.01em;}
.ff-bars {display:grid;gap:12px;margin:20px 0 6px;}
.ff-bar-row {display:grid;grid-template-columns:minmax(110px,1fr) 1.65fr 40px;align-items:center;gap:10px;}
.ff-bar-label {font-size:.79rem;color:#cfdae8;overflow-wrap:anywhere;}
.ff-track {height:12px;border-radius:4px;background:#263447;overflow:hidden;}
.ff-fill {height:100%;border-radius:4px;min-width:0;}
.ff-number {text-align:right;font-size:.86rem;font-weight:700;font-variant-numeric:tabular-nums;color:var(--ff-text);}
.ff-donut-row {display:flex;align-items:center;justify-content:center;gap:24px;flex-wrap:wrap;margin:18px 0;}
.ff-donut {width:142px;height:142px;border-radius:50%;display:grid;place-items:center;flex-shrink:0;}
.ff-donut-inner {width:106px;height:106px;background:var(--ff-panel);border-radius:50%;display:flex;flex-direction:column;align-items:center;justify-content:center;}
.ff-donut-inner strong {font-size:1.7rem;line-height:1.15;color:var(--ff-text);}
.ff-donut-inner span {font-size:.75rem;color:var(--ff-muted);}
.ff-legend {flex:1;min-width:116px;max-width:230px;}
.ff-legend-row {display:flex;justify-content:space-between;gap:10px;padding:6px 0;font-size:.8rem;color:#cbd8e8;}
.ff-swatch {display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:6px;}
.ff-note {border-top:1px solid var(--ff-border);margin-top:12px;padding-top:10px;color:var(--ff-muted);font-size:.79rem;line-height:1.5;}
.ff-stack {display:flex;height:18px;background:#263447;overflow:hidden;border-radius:6px;margin:14px 0 9px;}
.ff-stack span {height:100%;}
.ff-brand {font-size:1.45rem;font-weight:750;letter-spacing:-.04em;margin-bottom:.15rem;color:var(--ff-text);}
@media(max-width:1100px){.ff-grid {grid-template-columns:repeat(2,minmax(0,1fr));}.ff-panels{grid-template-columns:1fr;}}
@media(max-width:530px){.ff-grid{gap:8px}.ff-kpi{padding:10px;gap:8px;min-height:80px}.ff-icon{display:none}.ff-panel{padding:14px}.ff-bar-row{grid-template-columns:105px 1fr 30px;gap:7px}.ff-kpi-value{font-size:1.55rem}}
</style>'''

COLORS={'found':'#59d2ae','not_found':'#55b9f1','ambiguous':'#dcb36a','invalid_barcode':'#e38c91','database_unavailable':'#9aaac0','predicted':'#55b9f1','needs_review':'#dcb36a','invalid_ingredients':'#e38c91','model_unavailable':'#9aaac0'}


def label(text):
    text=str(text).replace('_',' ')
    return text if text.startswith('NOVA ') else text.capitalize()


def percent(n,total): return f'{100*n/total:.1f}%' if total else '—'


def kpis(items):
    return '<div class="ff-grid">'+''.join(f'<div class="ff-kpi"><div class="ff-icon" aria-hidden="true">{escape(icon)}</div><div><div class="ff-kpi-label">{escape(name)}</div><div class="ff-kpi-value">{n:,}</div></div></div>' for name,n,icon in items)+'</div>'


def bars(counts, order=None, color='#55b9f1'):
    keys=order if order is not None else sorted(counts,key=lambda k:(-counts[k],str(k)))
    if not keys: return '<div class="ff-note">No events in this snapshot.</div>'
    maximum=max((counts[k] for k in keys),default=0) or 1
    rows=[]
    for key in keys:
        n=counts[key]; width=100*n/maximum
        rows.append(f'<div class="ff-bar-row"><span class="ff-bar-label">{escape(label(key))}</span><div class="ff-track"><div class="ff-fill" style="width:{width:.4f}%;background:{COLORS.get(key,color)}"></div></div><span class="ff-number">{n:,}</span></div>')
    return '<div class="ff-bars">'+''.join(rows)+'</div>'


def panel(title,subtitle,content):
    return f'<section class="ff-panel"><h2>{escape(title)}</h2><div class="ff-sub">{escape(subtitle)}</div>{content}</section>'


def donut(success,total,counts):
    if not total: return '<div class="ff-note">No prediction requests in this snapshot.</div>'
    pct=100*success/total
    legend=''.join(f'<div class="ff-legend-row"><span><i class="ff-swatch" style="background:{COLORS.get(k,"#9aaac0")}"></i>{escape(label(k))}</span><strong>{n:,}</strong></div>' for k,n in sorted(counts.items(),key=lambda item:(-item[1],item[0])))
    # Ring encodes successful vs all other outcomes; legend colors show detailed counts.
    return (f'<div class="ff-donut-row"><div class="ff-donut" role="img" aria-label="{escape(percent(success,total))} successful prediction requests" style="background:conic-gradient(#55b9f1 0% {pct:.5f}%,#46566c {pct:.5f}% 100%)"><div class="ff-donut-inner"><strong>{success:,}</strong><span>Predicted / {total:,}</span></div></div><div class="ff-legend">{legend}</div></div><div class="ff-note"><b>{percent(success,total)}</b> of prediction requests returned a prediction. This is not model accuracy.</div>')


def stack(parts):
    total=sum(n for _,n,_ in parts)
    return '<div class="ff-stack">'+''.join(f'<span style="width:{100*n/total:.5f}%;background:{c}" title="{escape(name)}: {n}"></span>' for name,n,c in parts if total and n)+'</div>'+'<div class="ff-legend-row" style="flex-wrap:wrap">'+''.join(f'<span><i class="ff-swatch" style="background:{c}"></i>{escape(name)} <b>{n:,}</b></span>' for name,n,c in parts)+'</div>'


def overview(d):
    m=d['meta']
    cards=[('Kafka deliveries',m['received'],'⇄'),('Historical events',m['history_count'],'▤'),('Barcode scans',d['scans'],'▥'),('Prediction requests',d['predictions'],'ϟ'),('Products found',d['found'],'□'),('Successful predictions',d['predicted'],'✓'),('Rejected deliveries',m['rejected'],'×'),('Duplicates removed',m['duplicates'],'▣')]
    reconciliation=f'<div class="ff-recon"><b>Delivery reconciliation</b> &nbsp; {m["received"]:,} received = {m["history_count"]:,} historical + {m["rejected"]:,} rejected + {m["duplicates"]:,} duplicates.</div>'
    lookup=panel('Barcode lookup outcomes',f'{d["scans"]:,} scan events · {percent(d["found"],d["scans"])} found',bars(d['status']['barcode_scan']))
    prediction=panel('Prediction outcomes',f'{d["predictions"]:,} prediction requests',donut(d['predicted'],d['predictions'],d['status']['nova_prediction']))
    return kpis(cards)+reconciliation+'<div class="ff-panels">'+lookup+prediction+'</div>'


def stream_revisions(runs):
    """Map exact stream IDs to their highest numeric published revision."""
    import re
    latest={}
    for rid in runs:
        match=re.fullmatch(r'i10_6_stream_([0-9a-f]{12})_r([0-9]{6})',rid)
        if match:
            worker,rev=match.groups()
            if worker not in latest or int(rev)>int(latest[worker].rsplit('_r',1)[1]):
                latest[worker]=rid
    return latest


def render():
    import streamlit as st
    from src.streaming.analytics_db_access import reader_connection, list_runs, load_snapshot
    st.set_page_config(page_title='IngrediScope | Streaming Analytics',page_icon='📊',layout='wide',initial_sidebar_state='expanded')
    st.markdown(CSS,unsafe_allow_html=True)
    st.sidebar.markdown('<div class="ff-eyebrow">IngrediScope / BDA</div><div class="ff-brand">NOVA Analytics</div><div class="ff-sub">Streaming research dashboard</div>',unsafe_allow_html=True)
    page=st.sidebar.radio('Navigation',['Overview','NOVA analysis','Products','Time windows','Pipeline details'],label_visibility='collapsed')
    st.sidebar.divider()
    st.sidebar.button('Refresh published snapshots',width='stretch')
    live=st.sidebar.toggle('Follow latest revision',value=False)
    try:
        with reader_connection() as conn:
            runs=list_runs(conn)
    except Exception:
        st.error('Could not list published snapshots. Check PostgreSQL and refresh.'); return
    if not runs:
        st.warning('No published analytics snapshots. Refresh after the first publication.'); return
    if live:
        topics=sorted(stream_revisions(runs))
        if not topics:
            st.warning('No streaming revisions published yet.'); return
        selected=st.sidebar.selectbox('Worker / topic',topics,format_func=lambda x:'Stream / '+x,key='ff_live_topic')
        st.sidebar.caption('Automatically reads every 5 seconds while this session is active. Follows the selected worker only.')
    else:
        selected=st.sidebar.selectbox('Experiment snapshot',runs,index=len(runs)-1,format_func=lambda x:x.replace('i10_4a_history_','History / ').replace('i10_6_stream_','Stream / ').replace('_r',' / rev '))
    st.sidebar.caption('Read-only PostgreSQL · UTC\n\nRevisions are cumulative, never additive. Refresh rereads published data; it does not run Spark.')

    def refresh_content():
        try:
            with reader_connection() as conn:
                conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                rid=stream_revisions(list_runs(conn))[selected] if live else selected
                s=load_snapshot(conn,rid)
        except Exception:
            st.error('Could not read or verify the analytics snapshot. No fresh data displayed. Check PostgreSQL.'); return
        if live:
            st.caption(f'Following {selected} · revision {rid.rsplit("_r",1)[1]} · last verified read {datetime.now(timezone.utc):%H:%M:%S} UTC')
        render_snapshot(page,rid,s)

    if live:
        st.fragment(run_every=5)(refresh_content)()
    else:
        refresh_content()


def render_snapshot(page,rid,s):
    import pandas as pd
    import streamlit as st
    from src.streaming.analytics_db_access import digest
    d=dashboard_data(s); m=d['meta']
    heading='Streaming Analytics Dashboard' if page=='Overview' else page
    st.markdown(f'<div class="ff-header"><div><div class="ff-eyebrow">IngrediScope · Streaming intelligence</div><h1>{escape(heading)}</h1><div class="ff-sub">Kafka deliveries, barcode lookup activity and NOVA predictions</div></div><span class="ff-tag">Published snapshot · synthetic</span></div>',unsafe_allow_html=True)
    if page=='Overview':
        st.markdown(overview(d),unsafe_allow_html=True)
        st.caption('Synthetic test data only. Counts describe events, not people, food consumption or model accuracy.')
        with st.expander('Outcome tables'):
            for title,counts in [('Barcode scans',d['status']['barcode_scan']),('Predictions',d['status']['nova_prediction'])]:
                st.write(title); st.dataframe(pd.DataFrame([(label(k),v) for k,v in sorted(counts.items())],columns=['Outcome','Events']),hide_index=True,width='stretch')
    elif page=='NOVA analysis':
        rec=Counter({('Missing' if k==0 else f'NOVA {k}'):d['nova']['recorded'][k] for k in range(5)})
        pred=Counter({f'NOVA {k}':d['nova']['predicted'][k] for k in range(1,5)})
        st.markdown('<div class="ff-panels">'+panel('Recorded NOVA',f'{d["found"]:,} found scans',bars(rec,list(rec)))+panel('Predicted NOVA',f'{d["predicted"]:,} successful predictions',bars(pred,list(pred),color='#59d2ae'))+'</div>',unsafe_allow_html=True)
        st.caption('Separate populations. Missing is not a NOVA category. These counts cannot establish accuracy or health outcomes.')
    elif page=='Products':
        st.markdown(panel('Most scanned products','Successful lookups only · GTIN-14',bars(dict(d['products']),[k for k,n in d['products'][:10]])),unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(d['products'],columns=['GTIN-14','Found scans']),hide_index=True,width='stretch')
        st.caption('GTINs are strings; product names are not queried from the restricted catalogue.')
    elif page=='Time windows':
        st.markdown(panel('Window finalization','Only completed event-time windows appear below.',stack([('Finalized',m['finalized_events'],'#59d2ae'),('Pending',m['pending_events'],'#dcb36a')])),unsafe_allow_html=True)
        frame=pd.DataFrame(d['minutes'],columns=['Minute UTC','Barcode scans','Prediction requests'])
        if frame.empty: st.caption('No finalized windows yet.')
        else:
            st.bar_chart(frame,x='Minute UTC',y=['Barcode scans','Prediction requests'],stack=True)
            st.dataframe(frame,hide_index=True,width='stretch')
        st.caption('Missing minutes are not assumed to be zero. Pending events are included in history.')
    else:
        st.markdown(panel('Pipeline reconciliation','Kafka → Spark → Parquet → PostgreSQL',stack([('Historical',m['history_count'],'#59d2ae'),('Rejected',m['rejected'],'#e38c91'),('Duplicates',m['duplicates'],'#dcb36a')])),unsafe_allow_html=True)
        st.write('Selected snapshot'); st.code(rid); st.json(m); st.write('Snapshot SHA-256'); st.code(digest(s))
        st.caption('Immutable snapshot; no live infrastructure health or freshness claim.')


if __name__=='__main__': render()
