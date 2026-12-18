"""Banking transfer REST API (FastAPI + psycopg3 + CockroachDB)."""
import logging
import uuid
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query
from psycopg import errors
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

import db

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.open_pool()
    yield
    db.close_pool()


app = FastAPI(title="Distributed Bank (CockroachDB)", lifespan=lifespan)


class InsufficientFunds(Exception):
    pass


# ---------- models ----------
class AccountIn(BaseModel):
    full_name: str
    email: Optional[str] = None
    initial_balance: Decimal = Field(default=Decimal("0"), ge=0, max_digits=16, decimal_places=2)


class TransferIn(BaseModel):
    from_account: uuid.UUID
    to_account: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=16, decimal_places=2)


# ---------- ops ----------
@app.get("/health")
def health():
    """Also reports which CockroachDB node served the query (handy to show load balancing)."""
    def tx(conn):
        return conn.execute("SELECT crdb_internal.node_id()").fetchone()[0]
    return {"status": "ok", "served_by_node": db.run_transaction(tx)}


@app.get("/stats")
def stats():
    return db.stats


@app.get("/admin/invariant")
def invariant():
    """Consistency checks used after load tests."""
    def tx(conn):
        cur = conn.cursor(row_factory=dict_row)
        cur.execute("""SELECT
            (SELECT coalesce(sum(balance),0) FROM accounts)           AS total_balance,
            (SELECT coalesce(sum(delta),0)   FROM ledger_entries)      AS ledger_net,
            (SELECT count(*) FROM transfers)                           AS transfers,
            (SELECT count(*) FROM ledger_entries)                      AS ledger_entries,
            (SELECT count(*) FROM accounts WHERE balance < 0)          AS negative_balances""")
        return cur.fetchone()
    r = db.run_transaction(tx)
    r["ok"] = (r["ledger_net"] == 0 and r["ledger_entries"] == 2 * r["transfers"]
               and r["negative_balances"] == 0)
    return r


# ---------- accounts ----------
@app.post("/accounts", status_code=201)
def create_account(body: AccountIn):
    def tx(conn):
        cur = conn.cursor(row_factory=dict_row)
        cur.execute("INSERT INTO customers (full_name, email) VALUES (%s,%s) RETURNING id",
                    (body.full_name, body.email))
        cid = cur.fetchone()["id"]
        cur.execute("""INSERT INTO accounts (customer_id, balance) VALUES (%s,%s)
                       RETURNING id, customer_id, balance, currency""", (cid, body.initial_balance))
        return cur.fetchone()
    try:
        return db.run_transaction(tx)
    except errors.UniqueViolation:
        raise HTTPException(409, "email already exists")


@app.get("/accounts")
def list_accounts(limit: int = Query(100, le=5000)):
    def tx(conn):
        cur = conn.cursor(row_factory=dict_row)
        cur.execute("SELECT id, balance FROM accounts LIMIT %s", (limit,))
        return cur.fetchall()
    return db.run_transaction(tx)


@app.get("/accounts/{account_id}")
def get_account(account_id: uuid.UUID):
    def tx(conn):
        cur = conn.cursor(row_factory=dict_row)
        cur.execute("SELECT id, customer_id, balance, currency FROM accounts WHERE id=%s", (account_id,))
        return cur.fetchone()
    row = db.run_transaction(tx)
    if not row:
        raise HTTPException(404, "account not found")
    return row


# ---------- transfers ----------
@app.post("/transfers", status_code=201)
def create_transfer(body: TransferIn, idempotency_key: uuid.UUID = Header(..., alias="Idempotency-Key")):
    """Move money atomically. Sending the same Idempotency-Key again returns the original result."""
    if body.from_account == body.to_account:
        raise HTTPException(400, "cannot transfer to the same account")

    def tx(conn):
        cur = conn.cursor(row_factory=dict_row)
        # 1. Claim the idempotency key. If it already exists -> this is a duplicate/retry.
        cur.execute("""INSERT INTO transfers (idempotency_key, from_account, to_account, amount)
                       VALUES (%s,%s,%s,%s)
                       ON CONFLICT (idempotency_key) DO NOTHING
                       RETURNING id, idempotency_key, from_account, to_account, amount, status""",
                    (idempotency_key, body.from_account, body.to_account, body.amount))
        row = cur.fetchone()
        if row is None:
            cur.execute("""SELECT id, idempotency_key, from_account, to_account, amount, status
                           FROM transfers WHERE idempotency_key=%s""", (idempotency_key,))
            existing = cur.fetchone()
            existing["duplicate"] = True
            return existing
        # 2. Debit (guarded) then credit.
        cur.execute("UPDATE accounts SET balance = balance - %s WHERE id=%s AND balance >= %s RETURNING id",
                    (body.amount, body.from_account, body.amount))
        if cur.fetchone() is None:
            raise InsufficientFunds()          # raising rolls back the whole txn incl. step 1
        cur.execute("UPDATE accounts SET balance = balance + %s WHERE id=%s", (body.amount, body.to_account))
        # 3. Double-entry ledger.
        cur.execute("""INSERT INTO ledger_entries (transfer_id, account_id, delta)
                       VALUES (%s,%s,%s), (%s,%s,%s)""",
                    (row["id"], body.from_account, -body.amount, row["id"], body.to_account, body.amount))
        row["duplicate"] = False
        return row

    try:
        return db.run_transaction(tx)
    except InsufficientFunds:
        raise HTTPException(422, "insufficient funds")
    except errors.ForeignKeyViolation:
        raise HTTPException(404, "unknown account")
    except RuntimeError as e:                   # retries exhausted
        raise HTTPException(503, str(e))


@app.get("/transfers/{transfer_id}")
def get_transfer(transfer_id: uuid.UUID):
    def tx(conn):
        cur = conn.cursor(row_factory=dict_row)
        cur.execute("SELECT * FROM transfers WHERE id=%s", (transfer_id,))
        return cur.fetchone()
    row = db.run_transaction(tx)
    if not row:
        raise HTTPException(404, "transfer not found")
    return row
