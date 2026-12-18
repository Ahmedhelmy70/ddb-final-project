# Demo / stress-test script (use this for screenshots + the video)

1. `make up` -> open DB Console http://localhost:8080 (3 live nodes) and HAProxy http://localhost:8404 (3 green).
2. `curl localhost:8000/health` several times -> `served_by_node` changes (load balancing).
3. Terminal 1: `python loadtest/concurrent_transfers.py --total 20000 --workers 50`
4. Terminal 2 (while it runs): `make kill-node` -> HAProxy shows roach2 DOWN; requests keep succeeding; `curl localhost:8000/stats` shows `connection_retries` increase.
5. Wait for the load test to end: it must print **PASS** (no money lost despite the crash).
6. `make start-node` -> node rejoins, ranges rebalance (DB Console -> Metrics / Replication).
7. Contention test: `make load-hot` -> high `serialization_retries`, still PASS. Duplicate sends (`--dup-rate`) never double-apply.
8. `make stats` -> screenshot of statements per node + leaseholders per node.
9. (Optional) kill 2 nodes -> cluster unavailable (no Raft quorum); restart -> recovers. Explains why >= 3 nodes.
