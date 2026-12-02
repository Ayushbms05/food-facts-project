"""I10.6b: local insert/select-only snapshot publisher. Run in .venv-integration."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import time

from .analytics_db_access import ROOT, ALL_TABLES, password_from, reader_connection, load_snapshot
from .test_i10_4b_analytics_storage import BASE, META, TABLES, digest, require, validate_snapshot, readback

ROLE = 'food_analytics_writer'
SECRET = ROOT / 'infra/.env.analytics-writer'
CATALOGUE = ('off_products', 'curated_links', 'barcode_conflicts')


def connection():
    import psycopg
    require(SECRET.is_file() and not SECRET.is_symlink() and stat.S_IMODE(SECRET.stat().st_mode) == 0o600,
            'Writer secret must be a regular mode-0600 file')
    return psycopg.connect(host='127.0.0.1', port=5432, dbname='foodfacts', user=ROLE,
        password=password_from(SECRET, 'ANALYTICS_WRITER_PASSWORD'), connect_timeout=5,
        options='-c statement_timeout=10000 -c lock_timeout=5000')


def provision():
    import psycopg
    from psycopg import sql
    rel = str(SECRET.relative_to(ROOT))
    require(subprocess.run(['git','check-ignore','-q',rel],cwd=ROOT).returncode == 0,'Ignore writer secret first')
    require(not subprocess.check_output(['git','ls-files','--',rel],cwd=ROOT).strip(),'Writer secret tracked; stop')
    require(not SECRET.exists() and not SECRET.is_symlink(),'Writer secret exists; use --verify-only')
    pwd = secrets.token_hex(24)
    with psycopg.connect(host='127.0.0.1',port=5432,dbname='foodfacts',user='food_admin',
            password=password_from(ROOT/'infra/.env','POSTGRES_PASSWORD'),connect_timeout=5,
            options='-c statement_timeout=10000 -c lock_timeout=5000') as conn:
        require(conn.execute('SELECT 1 FROM pg_roles WHERE rolname=%s',(ROLE,)).fetchone() is None,'Writer role exists; no reset')
        verifier=conn.pgconn.encrypt_password(pwd.encode(),ROLE.encode(),b'scram-sha-256').decode()
        conn.execute(sql.SQL('CREATE ROLE food_analytics_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 3 PASSWORD {}').format(sql.Literal(verifier)))
        conn.execute('GRANT CONNECT ON DATABASE foodfacts TO food_analytics_writer')
        conn.execute('GRANT USAGE ON SCHEMA analytics TO food_analytics_writer')
        conn.execute('GRANT SELECT, INSERT ON '+', '.join('analytics.'+t for t in ALL_TABLES)+' TO food_analytics_writer')
        with os.fdopen(os.open(SECRET,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as out:
            out.write('ANALYTICS_WRITER_PASSWORD='+pwd+'\n')
    # If the transaction outcome is uncertain preserve both role and secret; never reset automatically.


def verify():
    import psycopg
    with connection() as conn:
        role=conn.execute('SELECT current_user,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,rolinherit FROM pg_roles WHERE rolname=current_user').fetchone()
        require(role==(ROLE,False,False,False,False,False,False),'Unexpected role attributes')
        require(conn.execute('SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=current_user)').fetchone()[0]==0,'Unexpected membership')
        require(conn.execute("SELECT has_schema_privilege(current_user,'analytics','USAGE'),has_schema_privilege(current_user,'analytics','CREATE')").fetchone()==(True,False),'Unexpected schema permissions')
        for schema,tables in [('analytics',ALL_TABLES),('catalogue',CATALOGUE)]:
            for table in tables:
                r=conn.execute('SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s AND c.relname=%s',(schema,table)).fetchone()
                require(r is not None,'Missing table '+table)
                for privilege in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'):
                    allowed=schema=='analytics' and privilege in ('SELECT','INSERT')
                    require(conn.execute('SELECT has_table_privilege(current_user,%s::oid,%s)',(r[0],privilege)).fetchone()[0]==allowed,'Unexpected privilege '+schema+'.'+table+' '+privilege)
                    if privilege in ('SELECT','INSERT','UPDATE','REFERENCES'):
                        require(conn.execute('SELECT has_any_column_privilege(current_user,%s::oid,%s)',(r[0],privilege)).fetchone()[0]==allowed,'Unexpected column privilege')
                print('PASS:',schema+'.'+table,'scoped permissions')
    for query in ('UPDATE analytics.pipeline_runs SET received=received WHERE FALSE','DELETE FROM analytics.pipeline_runs WHERE FALSE'):
        with connection() as conn:
            try: conn.execute(query)
            except psycopg.errors.InsufficientPrivilege: conn.rollback()
            else:
                conn.rollback(); raise RuntimeError('Unexpected write permission')
    print('SUCCESS: restricted analytics writer verified; no catalogue access or UPDATE/DELETE on checked tables.')


def publish_once(conn,s,sha):
    """Transaction belongs to caller. No schema creation or update/delete."""
    validate_snapshot(s); require(digest(s)==sha,'Snapshot digest mismatch')
    m=s['metadata']; rid=m['run_id']
    conn.execute('SELECT pg_advisory_xact_lock(10402)')
    old=conn.execute('SELECT snapshot_sha256 FROM analytics.pipeline_runs WHERE run_id=%s',(rid,)).fetchone()
    if old is None:
        conn.execute(f"INSERT INTO analytics.pipeline_runs ({','.join(META)},snapshot_sha256) VALUES ({','.join(['%s']*(len(META)+1))})",tuple(m[k] for k in META)+(sha,))
        for table,cols in TABLES.items():
            if s['tables'][table]:
                with conn.cursor() as cur:
                    cur.executemany(f"INSERT INTO analytics.{table} (run_id,{','.join(cols)}) VALUES ({','.join(['%s']*(len(cols)+1))})",[(rid,*row) for row in s['tables'][table]])
    else: require(old[0]==sha,'Conflicting existing revision; no overwrite')
    readback(conn,s,sha)
    return old is None


def publish_file(path):
    path=Path(path).resolve()
    match=re.fullmatch(r'i10_6b_worker_([0-9a-f]{12})',path.parent.name)
    revision=re.fullmatch(r'snapshot_([0-9]{6})\.json',path.name)
    require(path.parent.parent==BASE.resolve() and match and revision,'Unexpected worker snapshot path')
    obj=json.loads(path.read_text()); s=obj['snapshot']; sha=obj['sha256']
    require(s['metadata']['run_id']==f'i10_6_stream_{match[1]}_r{revision[1]}','Snapshot/path identity mismatch')
    start=time.monotonic()
    with connection() as conn: inserted=publish_once(conn,s,sha)
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        require(load_snapshot(conn,s['metadata']['run_id'])==s,'Reader snapshot mismatch')
    print(json.dumps(dict(run_id=s['metadata']['run_id'],sha256=sha,inserted=inserted,reader_exact_match=True,seconds=time.monotonic()-start)))


def self_test():
    from unittest.mock import MagicMock, patch
    from .test_i10_5_dashboard import fixture
    s=fixture(); sha=digest(s)
    for old,expected in [(None,True),((sha,),False),(("0"*64,),None)]:
        conn=MagicMock(); conn.execute.return_value.fetchone.return_value=old
        with patch(__name__+'.readback') as check:
            if expected is None:
                try: publish_once(conn,s,sha)
                except RuntimeError: pass
                else: raise RuntimeError('Digest conflict accepted')
                require(not check.called,'Conflict readback unexpected')
            else:
                require(publish_once(conn,s,sha)==expected,'Insert/replay result mismatch')
                check.assert_called_once_with(conn,s,sha)
        statements=[c.args[0].strip().upper() for c in conn.execute.call_args_list]
        require(all(q.startswith(('SELECT','INSERT')) for q in statements),'Unexpected SQL mutation')
        require(sum(q.startswith('INSERT') for q in statements)==int(expected is True),'Unexpected metadata insert')
    conn=MagicMock()
    try: publish_once(conn,s,'0'*64)
    except RuntimeError: pass
    else: raise RuntimeError('Bad local digest accepted')
    require(not conn.execute.called,'Bad local digest reached database')
    print('PASS: mocked first insert, idempotent replay, conflict refusal and digest rejection; no DDL')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true'); g.add_argument('--provision',action='store_true'); g.add_argument('--verify-only',action='store_true'); g.add_argument('--publish-snapshot'); a=p.parse_args()
    if a.self_test: self_test()
    elif a.publish_snapshot: publish_file(a.publish_snapshot)
    else:
        if a.provision: provision()
        verify()
