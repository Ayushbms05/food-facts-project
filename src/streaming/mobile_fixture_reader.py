"""Local, read-only access to V2 development-fixture aggregates."""
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
from .mobile_stream_db import SCHEMA, MARKER, read, require
from .mobile_stream_history import TOPIC_PATTERN

ROOT = Path(__file__).resolve().parents[2]
SECRET = ROOT / 'data/phase2_v2_fixture_reader.secret'
ROLE = 'food_v2_fixture_reader'
MAX_TOPICS = 1000


def credential():
    require(SECRET.is_file() and not SECRET.is_symlink() and SECRET.resolve()==SECRET.absolute() and stat.S_IMODE(SECRET.stat().st_mode)==0o600 and SECRET.stat().st_size==65, 'Expected private local reader credential; provision first')
    value=SECRET.read_text().strip()
    require(re.fullmatch('[0-9a-f]{64}',value), 'Invalid reader credential format')
    return value


def connection():
    import psycopg
    return psycopg.connect(host='127.0.0.1',port=5432,dbname='foodfacts',user=ROLE,password=credential(),connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=10000 -c lock_timeout=5000')


def identity(conn):
    require(conn.execute('SELECT current_database(),current_user').fetchone()==('foodfacts',ROLE),'Unexpected reader identity')
    require(conn.execute('SHOW transaction_read_only').fetchone()==('on',),'Reader transaction must be read-only')


def verify_permissions(conn):
    identity(conn)
    require(conn.execute('SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,rolinherit FROM pg_roles WHERE rolname=current_user').fetchone()==(False,)*6,'Unexpected reader role attributes')
    require(conn.execute('SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=current_user)').fetchone()==(0,),'Unexpected reader memberships')
    require(conn.execute("SELECT has_schema_privilege(current_user,%s,'USAGE'),has_schema_privilege(current_user,%s,'CREATE')",(SCHEMA,SCHEMA)).fetchone()==(True,False),'Unexpected fixture schema permissions')
    # Include column grants and all ordinary application tables/views, not just V2.
    rows=conn.execute("""SELECT n.nspname,c.relname,
        has_table_privilege(current_user,c.oid,'SELECT'),
        has_any_column_privilege(current_user,c.oid,'SELECT'),
        has_table_privilege(current_user,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'),
        has_any_column_privilege(current_user,c.oid,'INSERT,UPDATE,REFERENCES')
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname NOT LIKE 'pg_%%' AND n.nspname <> 'information_schema'
        AND c.relkind IN ('r','p','v','m','f')""").fetchall()
    expected={(SCHEMA,'snapshots'),(SCHEMA,'window_counts')}
    seen=set()
    for schema,table,select,select_column,write,write_column in rows:
        allowed=(schema,table) in expected
        require((select,select_column,write,write_column)==(allowed,allowed,False,False),'Unexpected application table access; stop')
        if allowed: seen.add((schema,table))
    require(seen==expected,'Missing fixture tables')


def provision_reader():
    import psycopg
    from psycopg import sql
    from src.integration.api_db_access import read_password
    rel=str(SECRET.relative_to(ROOT))
    require(SECRET.parent.is_dir() and SECRET.parent.resolve()==SECRET.parent.absolute(),'Unsafe credential directory')
    require(subprocess.run(['git','check-ignore','-q',rel],cwd=ROOT).returncode==0,'Reader credential must be ignored')
    require(not subprocess.check_output(['git','ls-files','--',rel],cwd=ROOT).strip(),'Reader credential must not be tracked')
    if SECRET.exists() or SECRET.is_symlink():
        with connection() as conn: verify_permissions(conn)
        print('PASS: existing restricted reader verified; no credential reset')
        return
    pwd=secrets.token_hex(32)
    with psycopg.connect(host='127.0.0.1',port=5432,dbname='foodfacts',user='food_admin',password=read_password(ROOT/'infra/.env','POSTGRES_PASSWORD'),connect_timeout=5,options='-c statement_timeout=10000 -c lock_timeout=5000') as conn:
        require(conn.execute('SELECT current_database(),current_user').fetchone()==('foodfacts','food_admin'),'Unexpected administrator identity')
        conn.execute('SELECT pg_advisory_xact_lock(20260301)')
        require(conn.execute("SELECT pg_get_userbyid(nspowner),obj_description(oid,'pg_namespace') FROM pg_namespace WHERE nspname=%s",(SCHEMA,)).fetchone()==('food_admin',MARKER),'Expected verified fixture schema')
        require(conn.execute('SELECT 1 FROM pg_roles WHERE rolname=%s',(ROLE,)).fetchone() is None,'Reader role exists but credential absent; no automatic reset')
        verifier=conn.pgconn.encrypt_password(pwd.encode(),ROLE.encode(),b'scram-sha-256').decode()
        conn.execute(sql.SQL('CREATE ROLE food_v2_fixture_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 5 PASSWORD {}').format(sql.Literal(verifier)))
        conn.execute('GRANT CONNECT ON DATABASE foodfacts TO food_v2_fixture_reader')
        conn.execute('GRANT USAGE ON SCHEMA analytics_v2_fixture TO food_v2_fixture_reader')
        conn.execute('GRANT SELECT ON analytics_v2_fixture.snapshots,analytics_v2_fixture.window_counts TO food_v2_fixture_reader')
        conn.execute('ALTER ROLE food_v2_fixture_reader SET default_transaction_read_only=on')
        conn.execute("ALTER ROLE food_v2_fixture_reader SET statement_timeout='10s'")
        # Preserve secret if commit outcome is uncertain; never reset automatically.
        with os.fdopen(os.open(SECRET,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:
            f.write(pwd+'\n');f.flush();os.fsync(f.fileno())
    with connection() as conn: verify_permissions(conn)
    print('PASS: dedicated fixture reader provisioned and verified')


def list_latest(conn):
    identity(conn)
    rows=conn.execute('SELECT topic,max(revision) FROM analytics_v2_fixture.snapshots GROUP BY topic ORDER BY topic LIMIT %s',(MAX_TOPICS+1,)).fetchall()
    require(len(rows)<=MAX_TOPICS,'Too many fixture topics')
    require(all(isinstance(t,str) and re.fullmatch(TOPIC_PATTERN,t) and type(r) is int and 1<=r<=10000 for t,r in rows),'Invalid fixture identity')
    return dict(rows)


def load_latest(conn,topic):
    require(isinstance(topic,str) and re.fullmatch(TOPIC_PATTERN,topic),'Fixture topic required')
    latest=list_latest(conn)
    require(topic in latest,'No committed fixture snapshot')
    return read(conn,topic,latest[topic])


def verify_reader():
    import psycopg
    with connection() as conn:
        verify_permissions(conn)
        latest=list_latest(conn)
        require(latest,'No committed fixture snapshots')
        for t,r in latest.items(): read(conn,t,r)
    # Explicit denial independent of session read-only flag; zero-row write, rollback.
    with connection() as conn:
        conn.execute('SET TRANSACTION READ WRITE')
        try: conn.execute('UPDATE analytics_v2_fixture.window_counts SET event_count=event_count WHERE FALSE')
        except psycopg.errors.InsufficientPrivilege: conn.rollback()
        else:
            conn.rollback();raise RuntimeError('Unexpected UPDATE access')
    print('PASS: scoped table and column permissions; UPDATE denied')
    print('PASS: latest fixture snapshots verified:',len(latest))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--provision',action='store_true');g.add_argument('--verify',action='store_true');a=p.parse_args()
    try:
        if a.provision: provision_reader()
        verify_reader()
    except Exception as e:
        print('ABORT: fixture reader setup/verification failed ('+type(e).__name__+'). Inspect locally; do not print credentials.')
        if isinstance(e,RuntimeError): print(str(e))
        raise SystemExit(1)
