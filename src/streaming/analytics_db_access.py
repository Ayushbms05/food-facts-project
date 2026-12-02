"""I10.5a: provision a restricted dashboard login and verify published snapshots."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
from datetime import datetime, timezone

from .test_i10_4b_analytics_storage import META, TABLES, digest, validate_snapshot, require

ROOT = Path(__file__).resolve().parents[2]
SECRET = ROOT / 'infra/.env.analytics'
ROLE = 'food_analytics_reader'
ALL_TABLES = ('pipeline_runs', *TABLES)
REPORT = ROOT / 'data/backend/streaming/i10_5a_reader_report.json'


def password_from(path, key):
    values = [s.split('=', 1)[1] for s in path.read_text().splitlines() if s.startswith(key + '=')]
    require(len(values) == 1 and re.fullmatch('[0-9a-f]{48}', values[0]), f'Invalid credential format in {path.name}; inspect privately')
    return values[0]


def reader_connection():
    import psycopg
    require(SECRET.is_file() and not SECRET.is_symlink() and stat.S_IMODE(SECRET.stat().st_mode) == 0o600, 'Reader secret must be a regular mode-0600 file')
    return psycopg.connect(host='127.0.0.1', port=5432, dbname='foodfacts', user=ROLE,
        password=password_from(SECRET, 'ANALYTICS_DB_PASSWORD'), connect_timeout=5,
        options='-c default_transaction_read_only=on -c statement_timeout=10000')


def list_runs(conn):
    return [r[0] for r in conn.execute('SELECT run_id FROM analytics.pipeline_runs ORDER BY run_id').fetchall()]


def load_snapshot(conn, run_id):
    row = conn.execute(f"SELECT {','.join(META)},snapshot_sha256 FROM analytics.pipeline_runs WHERE run_id=%s", (run_id,)).fetchone()
    require(row is not None, 'Selected run no longer exists')
    s = {'metadata': dict(zip(META, row[:-1])), 'tables': {}}
    for table, cols in TABLES.items():
        rows = conn.execute(f"SELECT {','.join(cols)} FROM analytics.{table} WHERE run_id=%s", (run_id,)).fetchall()
        s['tables'][table] = [list(r) for r in sorted(rows)]
    validate_snapshot(s)
    require(digest(s) == row[-1], 'Database snapshot fingerprint mismatch')
    return s


def provision():
    import psycopg
    from psycopg import sql
    rel = str(SECRET.relative_to(ROOT))
    require(subprocess.run(['git', 'check-ignore', '-q', rel], cwd=ROOT).returncode == 0, 'Ignore reader secret first')
    require(not subprocess.check_output(['git', 'ls-files', '--', rel], cwd=ROOT).strip(), 'Reader secret is already tracked; stop')
    require(not SECRET.exists() and not SECRET.is_symlink(), 'Reader secret already exists; use --verify-only or inspect privately')
    pwd = secrets.token_hex(24)
    with psycopg.connect(host='127.0.0.1', port=5432, dbname='foodfacts', user='food_admin',
          password=password_from(ROOT/'infra/.env', 'POSTGRES_PASSWORD'), connect_timeout=5,
          options='-c statement_timeout=10000 -c lock_timeout=5000') as conn:
        require(conn.execute('SELECT 1 FROM pg_roles WHERE rolname=%s', (ROLE,)).fetchone() is None, 'Reader role exists; no reset performed')
        verifier = conn.pgconn.encrypt_password(pwd.encode(), ROLE.encode(), b'scram-sha-256').decode()
        conn.execute(sql.SQL('CREATE ROLE food_analytics_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 5 PASSWORD {}').format(sql.Literal(verifier)))
        conn.execute('GRANT CONNECT ON DATABASE foodfacts TO food_analytics_reader')
        conn.execute('GRANT USAGE ON SCHEMA analytics TO food_analytics_reader')
        conn.execute('GRANT SELECT ON ' + ', '.join('analytics.'+t for t in ALL_TABLES) + ' TO food_analytics_reader')
        conn.execute('ALTER ROLE food_analytics_reader SET default_transaction_read_only = on')
        conn.execute("ALTER ROLE food_analytics_reader SET statement_timeout = '10s'")
        with os.fdopen(os.open(SECRET, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600), 'w') as f:
            f.write('ANALYTICS_DB_PASSWORD='+pwd+'\n')
    # Preserve secret if database commit is uncertain. Never auto-reset credentials.


def verify():
    import psycopg
    reference = json.loads((REPORT.parent/'i10_4b_analytics_snapshot.json').read_text())
    evidence = json.loads((REPORT.parent/'i10_4b_analytics_storage_report.json').read_text())
    require(evidence['passed'] is True and evidence['snapshot_sha256'] == reference['sha256'] == digest(reference['snapshot']), 'Need verified I10.4b snapshot')
    with reader_connection() as conn:
        role = conn.execute('SELECT current_user, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, rolinherit FROM pg_roles WHERE rolname=current_user').fetchone()
        require(role == (ROLE, False, False, False, False, False, False), 'Unexpected role attributes')
        require(conn.execute('SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=current_user)').fetchone()[0] == 0, 'Unexpected role membership')
        require(conn.execute('SHOW transaction_read_only').fetchone()[0] == 'on', 'Session is not read-only')
        require(conn.execute("SELECT has_schema_privilege(current_user,'analytics','USAGE'),has_schema_privilege(current_user,'analytics','CREATE')").fetchone() == (True,False), 'Unexpected analytics schema permissions')
        privileges = ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN')
        for name in ['analytics.'+t for t in ALL_TABLES] + ['catalogue.off_products','catalogue.curated_links','catalogue.barcode_conflicts']:
            oid = conn.execute('SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s AND c.relname=%s',tuple(name.split('.'))).fetchone()
            require(oid is not None, 'Missing table '+name)
            actual = [conn.execute('SELECT has_table_privilege(current_user,%s::oid,%s)',(oid[0],p)).fetchone()[0] for p in privileges]
            require(actual == [name.startswith('analytics.')]+[False]*7, 'Unexpected permissions on '+name)
            # Table-level grants alone do not detect column grants.
            for p in ('SELECT','INSERT','UPDATE','REFERENCES'):
                actual_col = conn.execute('SELECT has_any_column_privilege(current_user,%s::oid,%s)',(oid[0],p)).fetchone()[0]
                require(actual_col == (name.startswith('analytics.') and p=='SELECT'), 'Unexpected column permissions on '+name)
            print('PASS:',name,'scoped permissions')
        rid = reference['snapshot']['metadata']['run_id']
        require(rid in list_runs(conn), 'Verified run absent')
        s = load_snapshot(conn,rid)
        require(s == reference['snapshot'], 'Reader results differ from verified export')
    # Explicit privilege test even when the connection's read-only default is disabled.
    # Zero-row UPDATE, always rolled back; no data mutation is intended.
    with reader_connection() as conn:
        conn.execute('SET TRANSACTION READ WRITE')
        try:
            conn.execute('UPDATE analytics.pipeline_runs SET received=received WHERE FALSE')
        except psycopg.errors.InsufficientPrivilege:
            conn.rollback()
        else:
            conn.rollback()
            raise RuntimeError('Reader unexpectedly allowed UPDATE')
    result = {'experiment':'I10.5a','role':ROLE,'run_id':rid,'snapshot_sha256':digest(s),
        'analytics_tables_verified':len(ALL_TABLES),'catalogue_tables_denied':3,'update_denied':True,
        'snapshot_exact_match':True,'default_read_only':True,'checked_at_utc':datetime.now(timezone.utc).isoformat(),'passed':True}
    # Append-free evidence; repeat verification prints new evidence but preserves original report.
    if not REPORT.exists():
        with REPORT.open('x') as f: json.dump(result,f,indent=2)
    print(json.dumps(result,indent=2))
    print('SUCCESS: read-only analytics role and exact snapshot verified.')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--provision',action='store_true'); g.add_argument('--verify-only',action='store_true'); args=p.parse_args()
    if args.provision: provision()
    verify()
