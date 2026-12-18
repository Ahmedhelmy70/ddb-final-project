# Distributed Bank on CockroachDB

Final project for **Distributed Database Systems (Fall 2026)**, Faculty of Computers and Data Sciences, Alexandria University (Dr. Hatem; TAs: Eng. Zeina Sherif, Aly Sewelam).

A banking transfer system (REST API) running on a **3-node CockroachDB v23.1 cluster** behind **HAProxy**. The app handles serialization failures with retries, makes transfers idempotent, and fails over when a node dies. A load-test suite verifies that no money is ever created or lost.

**Team:** Ahmed Helmy Mohamed Alaam (23012028) and [teammate name and ID]

## Architecture

```
clients -> FastAPI app (:8000) -> HAProxy (:26257) -> roach1 | roach2 | roach3
           psycopg3 pool           round-robin +       Raft, 3 replicas per range
           retry + idempotency     HTTP health checks  DB Console :8080 / :8081 / :8082
                                   stats page :8404
```

| Service | Purpose | Host port |
|---|---|---|
| `roach1..3` | CockroachDB nodes (insecure mode, course project) | 8080, 8081, 8082 (DB Console) |
| `roach4` | Optional 4th node (`docker compose --profile four up -d`) | 8083 |
| `init` | One-shot job: `cockroach init`, schema, seed (1000 accounts), split + scatter | none |
| `haproxy` | SQL load balancer with health checks | 26257 (SQL), 8404 (stats) |
| `app` | FastAPI service | 8000 |

## Requirements

Docker with Compose v2, `make`, and Python 3.10+ (only for the tests and load scripts on the host).

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r loadtest/requirements.txt
```

## Quick start

```bash
make up          # build + start everything; waits for the init job to finish (Ctrl+C is safe afterwards)
curl localhost:8000/health        # {"status":"ok","served_by_node":N}
make test        # 4 integration tests
make load        # 5000 transfers, 50 workers, then invariant check
make stats       # node liveness / leaseholders / statistics
make reset       # stop and wipe all data
```

Useful pages: DB Console http://localhost:8080 and HAProxy stats http://localhost:8404.

## API

| Method and path | Description |
|---|---|
| `POST /accounts` | Create customer + account. Body: `{"full_name": "Ali", "email": "a@x.com", "initial_balance": "500"}` |
| `GET /accounts?limit=100`, `GET /accounts/{id}` | List accounts / read one balance |
| `POST /transfers` | Atomic transfer. **Header `Idempotency-Key: <uuid>` is required.** Body: `{"from_account": "<uuid>", "to_account": "<uuid>", "amount": "25.00"}` |
| `GET /transfers/{id}` | Read one transfer |
| `GET /health` | Liveness + `served_by_node` (which CockroachDB node answered) |
| `GET /stats` | App counters: transactions, serialization_retries, connection_retries, failed |
| `GET /admin/invariant` | Consistency check: total balance, ledger net, counts, negative balances |

Status codes for `POST /transfers`: `201` applied (a repeated key also returns 201 with `"duplicate": true`), `400` same account, `404` unknown account, `422` insufficient funds or invalid input, `503` retries exhausted (safe to resend with the same key).

```bash
curl -X POST localhost:8000/accounts -H 'content-type: application/json' \
     -d '{"full_name":"Ali","initial_balance":"500"}'

curl -X POST localhost:8000/transfers -H 'content-type: application/json' \
     -H "Idempotency-Key: $(uuidgen)" \
     -d '{"from_account":"<uuid>","to_account":"<uuid>","amount":"25.00"}'
```

## How the assignment requirements are met

| Requirement | Implementation |
|---|---|
| Schema suited for a distributed DB | UUID primary keys (no hot range), DECIMAL money, CHECK constraints, unique idempotency key, double-entry ledger, `num_replicas = 3`, pre-split + scatter (`db/`) |
| 2-4 nodes | 3 nodes by default, optional 4th via compose profile |
| Retry on failed serialization | `app/db.py: run_transaction()` retries SQLSTATE 40001 with exponential backoff + jitter (8 retries by default) |
| Idempotent sends | `Idempotency-Key` header + `UNIQUE (idempotency_key)` + `INSERT ... ON CONFLICT DO NOTHING`; a duplicate returns the stored result |
| Connection failover | HAProxy `/health?ready=1` checks + `shutdown-sessions`, pool connection check, retry on `OperationalError` |
| Load test, nodes utilised | `loadtest/concurrent_transfers.py`, `loadtest/locustfile.py`, `scripts/node_stats.sh` |
| Stress: take a node down | `make kill-node` while/before running `make load` |
| Stress: simultaneous inserts | 50 concurrent workers, optional `--hot N` contention and `--dup-rate` duplicate sends |

## Testing

```bash
make test        # pytest: transfer, idempotent duplicate, insufficient funds, 20-thread concurrent transfers
make load        # python loadtest/concurrent_transfers.py --total 5000 --workers 50
make load-hot    # --hot 5 --dup-rate 0.05  (heavy contention + duplicate requests)
locust -f loadtest/locustfile.py --host http://localhost:8000   # UI on :8089
```

After each run the load script checks that total balance is unchanged, the ledger nets to zero, there are exactly two ledger entries per transfer and no balance is negative.

### Node-failure demo

```bash
make kill-node       # hard-kills roach2 (simulates a crash)
make load            # runs against the remaining nodes
make start-node      # bring roach2 back
```

### Results (single Fedora machine, everything in Docker)

| | 3 nodes up | roach2 killed |
|---|---|---|
| Requests / workers | 5000 / 50 | 5000 / 50 |
| Throughput | 82 req/s | 82 req/s |
| 201 / 422 / 5xx | 4998 / 2 / 0 | 4998 / 2 / 0 |
| Latency p50 / p95 / max | 570 / 807 / 2521 ms | 508 / 798 / 9324 ms |
| Connection retries (app counter) | 0 | 7 |
| Invariant check | PASS | PASS |

The 422 responses are expected rejections (insufficient funds). Counters in `/stats` are cumulative since the app started. Throughput is modest because all components share one machine; see the report for the discussion.

## Project structure

```
app/         FastAPI app (main.py), retry/failover layer (db.py), Dockerfile
db/          01_schema.sql, 02_seed.sql, 03_split_scatter.sql
haproxy/     haproxy.cfg
loadtest/    concurrent_transfers.py, locustfile.py, requirements.txt
scripts/     init-cluster.sh, kill_node.sh, start_node.sh, node_stats.sh
tests/       test_api.py
docs/        ERD.md (+ erd.png), DEMO.md, WORK_SPLIT.md, report_outline.md
docker-compose.yml, Makefile
```

## Schema

`customers` 1-N `accounts`; `accounts` 1-N `transfers` (from / to); `transfers` 1-N `ledger_entries` (exactly two per transfer: debit and credit). See `docs/ERD.md` and `docs/erd.png`.

## Limitations

Insecure mode (no TLS or passwords), a single app worker, and one machine for the whole stack. Not production-ready by design.
