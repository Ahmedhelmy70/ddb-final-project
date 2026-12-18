"""DB access layer: connection pool + transaction runner with retry/failover.

run_transaction() is the heart of the project requirements:
  * Retry on failed serialization  -> SQLSTATE 40001 (psycopg.errors.SerializationFailure)
  * Connection failover            -> OperationalError / PoolTimeout: the pool discards the dead
                                      connection and HAProxy routes the new one to a live node
  * Idempotent sends               -> safe to retry blindly because the SQL itself is idempotent
                                      (see transfer logic in main.py, UNIQUE idempotency_key)
"""
import logging
import os
import random
import threading
import time

import psycopg
from psycopg import errors
from psycopg_pool import ConnectionPool, PoolTimeout

log = logging.getLogger("db")

DSN = os.getenv("DATABASE_URL", "postgresql://root@localhost:26257/bank?sslmode=disable")
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "8"))

pool = ConnectionPool(
    DSN,
    min_size=int(os.getenv("POOL_MIN", "5")),
    max_size=int(os.getenv("POOL_MAX", "20")),
    open=False,
    check=ConnectionPool.check_connection,   # test connection before handing it out
    max_lifetime=300,                        # recycle so connections rebalance across nodes
    reconnect_timeout=30,
    timeout=30,
    kwargs={"connect_timeout": 5},
)

_lock = threading.Lock()
stats = {"transactions": 0, "serialization_retries": 0, "connection_retries": 0, "failed": 0}


def _bump(key: str) -> None:
    with _lock:
        stats[key] += 1


def open_pool() -> None:
    pool.open(wait=True, timeout=60)


def close_pool() -> None:
    pool.close()


def run_transaction(fn, max_retries: int = MAX_RETRIES):
    """Run fn(conn) inside one transaction; commit on success, retry on transient errors.

    fn must be re-runnable: it is executed again from scratch on every retry.
    Business errors (IntegrityError, our own exceptions...) are NOT retried.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            with pool.connection() as conn:       # commit on exit, rollback on exception
                result = fn(conn)
            _bump("transactions")
            return result
        except errors.SerializationFailure as e:  # 40001: contention, just retry
            _bump("serialization_retries")
            reason = f"serialization failure ({e.sqlstate})"
        except (psycopg.OperationalError, PoolTimeout) as e:  # node died / conn dropped / ambiguous commit
            _bump("connection_retries")
            reason = f"connection problem ({type(e).__name__})"
        except Exception:
            _bump("failed")
            raise

        if attempt > max_retries:
            _bump("failed")
            raise RuntimeError(f"transaction gave up after {attempt} attempts: {reason}")
        # exponential backoff with jitter
        sleep = min(2.0, 0.05 * (2 ** attempt)) * random.uniform(0.5, 1.5)
        log.warning("retrying (attempt %d): %s, sleeping %.2fs", attempt, reason, sleep)
        time.sleep(sleep)
