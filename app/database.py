"""Database selection and the small DB-API boundary shared by both backends."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
import atexit
import hashlib
import os
from pathlib import Path
import re
import sqlite3
from threading import Lock
import time

ROOT = Path(__file__).resolve().parents[1]
_pools = {}
_pool_lock = Lock()
_metrics = ContextVar('database_metrics', default=None)


@dataclass
class Metrics:
    queries: int = 0
    connections: int = 0
    milliseconds: float = 0


def start_metrics():
    metrics = Metrics()
    return metrics, _metrics.set(metrics)


def stop_metrics(token):
    _metrics.reset(token)


def postgres_pool(target):
    # PgBouncer pools server connections; this pool also reuses the application's
    # TCP/TLS connections instead of performing a new handshake for every helper.
    from psycopg_pool import ConnectionPool
    with _pool_lock:
        if target not in _pools:
            pool = ConnectionPool(str(target), min_size=0,
                max_size=int(os.getenv('DATABASE_POOL_SIZE', '4')), max_idle=60,
                max_lifetime=300, timeout=3, max_waiting=8,
                kwargs={'row_factory':row_factory,'connect_timeout':5,'prepare_threshold':None,
                        'keepalives':1,'keepalives_idle':30,'keepalives_interval':5,
                        'keepalives_count':2,'tcp_user_timeout':5000,'autocommit':True},
                check=ConnectionPool.check_connection, open=False)
            pool.open()
            _pools[target] = pool
        return _pools[target]


def close_pools():
    with _pool_lock:
        for pool in _pools.values(): pool.close(timeout=0)
        _pools.clear()


atexit.register(close_pools)


def is_postgres(target):
    return str(target).startswith(('postgresql://', 'postgres://'))


def target(explicit=None):
    # An explicit target isolates tests and scripts from the app's environment.
    if explicit is not None:
        return str(explicit) if is_postgres(explicit) else Path(explicit)
    backend = os.getenv('DATABASE_BACKEND', 'sqlite').strip().lower()
    if backend == 'sqlite':
        return Path(os.getenv('DATABASE_PATH') or ROOT / '.local/mvp.sqlite3')
    if backend != 'postgres':
        raise ValueError('DATABASE_BACKEND must be sqlite or postgres')
    url = os.getenv('DATABASE_URL', '').strip()
    if not is_postgres(url):
        raise ValueError('DATABASE_BACKEND=postgres requires a PostgreSQL DATABASE_URL')
    return url


class Row(dict):
    """Keep named access and SQLite's positional scalar access at the boundary."""
    def __getitem__(self, key):
        return list(self.values())[key] if isinstance(key, int) else super().__getitem__(key)


def row_factory(cursor):
    if cursor.description is None:
        return lambda values: Row()
    names = [column.name for column in cursor.description]
    return lambda values: Row(zip(names, values))


def postgres_parameters(sql):
    # All app queries use qmark bindings. Never replace question marks inside
    # SQL string literals, quoted identifiers, or comments. Values stay bound.
    tokens = re.split(r"('(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|--[^\n]*(?:\n|$)|/\*.*?\*/)", sql, flags=re.S)
    return ''.join(piece.replace('%', '%%') if i % 2 else piece.replace('%', '%%').replace('?', '%s')
                   for i, piece in enumerate(tokens))


class PostgresConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=None):
        # Without bindings, leave literal percent signs untouched.
        started = time.perf_counter()
        try:
            return self.connection.execute(postgres_parameters(sql) if params is not None else sql, params)
        finally:
            metrics = _metrics.get()
            if metrics:
                metrics.queries += 1
                metrics.milliseconds += (time.perf_counter() - started) * 1000

    def executemany(self, sql, rows):
        cursor = self.connection.cursor()
        cursor.executemany(postgres_parameters(sql), rows)
        return cursor


def read_many(connection, queries):
    """Send independent reads in one PostgreSQL pipeline; keep SQLite portable."""
    if isinstance(connection, sqlite3.Connection):
        return [connection.execute(sql,params).fetchall() for sql,params in queries]
    metrics=_metrics.get()
    previous=metrics.milliseconds if metrics else 0
    started=time.perf_counter()
    try:
        with connection.connection.pipeline():
            cursors=[connection.execute(sql,params) for sql,params in queries]
        return [cursor.fetchall() for cursor in cursors]
    finally:
        if metrics:metrics.milliseconds=previous+(time.perf_counter()-started)*1000


@contextmanager
def connect(target, *, reuse=True, read_only=False):
    if is_postgres(target):
        import psycopg
        metrics = _metrics.get()
        started = time.perf_counter()
        manager = postgres_pool(target).connection() if reuse else psycopg.connect(
            str(target), row_factory=row_factory, connect_timeout=15, prepare_threshold=None)
        finished=None
        try:
            with manager as connection:
                if metrics:
                    metrics.connections += 1
                    metrics.milliseconds += (time.perf_counter() - started) * 1000
                transaction=connection.transaction() if reuse and not read_only else nullcontext()
                with transaction:
                    try:
                        yield PostgresConnection(connection)
                    finally:
                        finished=time.perf_counter()
        finally:
            if metrics and finished is not None:
                metrics.milliseconds += (time.perf_counter() - finished) * 1000
        return
    connection = sqlite3.connect(str(target), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def transient_errors():
    import psycopg
    from psycopg_pool import PoolTimeout, TooManyRequests
    return (psycopg.OperationalError, PoolTimeout, TooManyRequests)


def lock_writes(connection, name):
    if isinstance(connection, sqlite3.Connection):
        connection.execute('BEGIN IMMEDIATE')
    else:
        # Transaction-scoped advisory locks work with Neon transaction pooling.
        key = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], 'big', signed=True)
        connection.execute('SELECT pg_advisory_xact_lock(?)', (key,))


def columns(connection, table):
    if isinstance(connection, sqlite3.Connection):
        return {row['name'] for row in connection.execute(f'PRAGMA table_info({table})')}
    return {row['column_name'] for row in connection.execute(
        'SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name=?', (table,))}


def migrate_postgres(connection):
    """Apply immutable, numbered SQL migrations under one transaction and lock."""
    lock_writes(connection, 'invest-iq-schema-and-seed')
    connection.execute('''CREATE TABLE IF NOT EXISTS schema_migrations(
        version TEXT PRIMARY KEY, checksum TEXT NOT NULL,
        applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    for file in sorted((ROOT / 'app/migrations/postgres').glob('*.sql')):
        sql = file.read_text()
        checksum = hashlib.sha256(sql.encode()).hexdigest()
        applied = connection.execute('SELECT checksum FROM schema_migrations WHERE version=?', (file.name,)).fetchone()
        if applied:
            if applied['checksum'] != checksum:
                raise RuntimeError(f'Applied database migration was changed: {file.name}')
            continue
        connection.execute(sql)
        connection.execute('INSERT INTO schema_migrations(version,checksum) VALUES (?,?)', (file.name, checksum))
