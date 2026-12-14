import os
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

pool = ConnectionPool(os.getenv('DATABASE_URL', ''), open=False, min_size=0, max_size=8, max_idle=25,
                      kwargs={'row_factory': dict_row})


def migrate():
    migrations = Path(__file__).resolve().parents[1] / 'migrations'
    with pool.connection() as conn:
        conn.execute('SELECT pg_advisory_xact_lock(514783901)')
        conn.execute('CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)')
        applied = {row['name'] for row in conn.execute('SELECT name FROM schema_migrations')}
        for migration in sorted(migrations.glob('*.sql')):
            if migration.name not in applied:
                conn.execute(migration.read_text(encoding='utf-8'))
                conn.execute('INSERT INTO schema_migrations (name) VALUES (%s)', (migration.name,))
