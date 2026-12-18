# Distributed Bank: CockroachDB v23.1

Banking transfer system for *Distributed Database Systems* (Fall 2026). 3-node CockroachDB cluster behind HAProxy, FastAPI REST app with serialization retry, idempotent transfers and connection failover.

```
client -> FastAPI app (:8000) -> HAProxy (:26257) -> roach1 | roach2 | roach3   (Raft, 3 replicas)
                                   stats :8404        DB Console :8080 / :8081 / :8082
```

## Run
```bash
make up          # builds app, starts 3 nodes + HAProxy, inits cluster, applies schema + seed (1000 accounts)
make test        # integration tests (pip install -r loadtest/requirements.txt first)
make load        # 5000 concurrent transfers + invariant check
make stats       # per-node utilisation evidence
make kill-node   # crash roach2 (see docs/DEMO.md)
make reset       # wipe everything
```

## API
```bash
curl -X POST localhost:8000/accounts -H 'content-type: application/json' -d '{"full_name":"Ali","initial_balance":"500"}'
curl -X POST localhost:8000/transfers -H 'content-type: application/json' -H "Idempotency-Key: $(uuidgen)" \
     -d '{"from_account":"<uuid>","to_account":"<uuid>","amount":"25.00"}'
curl localhost:8000/accounts/<uuid>      # also: GET /accounts, /transfers/<id>, /health, /stats, /admin/invariant
```

## Layout
```
app/        FastAPI app (main.py) + retry/failover layer (db.py)
db/         schema, seed, split+scatter SQL
haproxy/    load balancer config
loadtest/   concurrent_transfers.py, locustfile.py
scripts/    init, kill/start node, node stats
tests/      pytest integration tests
docs/       WORK_SPLIT.md, ERD.md, DEMO.md, report_outline.md
```
