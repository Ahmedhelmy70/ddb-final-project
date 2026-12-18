-- Banking transfer system schema (CockroachDB)
-- Design notes:
--  * UUID primary keys (gen_random_uuid) -> writes spread over the keyspace, no sequential hot-spot range.
--  * Money as DECIMAL, never FLOAT. CHECK (balance >= 0) is a last line of defence.
--  * transfers.idempotency_key UNIQUE -> a retried/duplicated request can never apply twice.
--  * Double-entry ledger: every transfer writes 2 rows (debit, credit) summing to 0.
CREATE DATABASE IF NOT EXISTS bank;
USE bank;

CREATE TABLE IF NOT EXISTS customers (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name  STRING NOT NULL,
    email      STRING UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS accounts (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES customers (id),
    balance     DECIMAL(18,2) NOT NULL DEFAULT 0 CHECK (balance >= 0),
    currency    STRING NOT NULL DEFAULT 'EGP',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    INDEX idx_accounts_customer (customer_id)
);

CREATE TABLE IF NOT EXISTS transfers (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key UUID NOT NULL UNIQUE,
    from_account    UUID NOT NULL REFERENCES accounts (id),
    to_account      UUID NOT NULL REFERENCES accounts (id),
    amount          DECIMAL(18,2) NOT NULL CHECK (amount > 0),
    status          STRING NOT NULL DEFAULT 'completed',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (from_account <> to_account)
);

CREATE TABLE IF NOT EXISTS ledger_entries (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transfer_id UUID NOT NULL REFERENCES transfers (id),
    account_id  UUID NOT NULL REFERENCES accounts (id),
    delta       DECIMAL(18,2) NOT NULL,          -- negative = debit, positive = credit
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    INDEX idx_ledger_account (account_id, created_at),
    INDEX idx_ledger_transfer (transfer_id)
);

-- Replicate every range 3 times (survives the loss of 1 node).
ALTER DATABASE bank CONFIGURE ZONE USING num_replicas = 3;
