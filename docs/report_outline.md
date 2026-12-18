# PDF report outline
1. Introduction: problem, chosen app (banking transfers), tech stack
2. Schema design & ERD (paste `docs/erd.png`), design decisions (see ERD.md)
3. Cluster architecture: CockroachDB nodes, Raft replication (3 replicas), HAProxy, docker-compose diagram
4. Application design: REST endpoints, project structure
5. Transaction handling: serialization retry (`db.run_transaction`), idempotent sends (`Idempotency-Key` + UNIQUE), connection failover (pool health check + HAProxy health check)
6. Testing: functional tests, load test results (req/s, latency, retries, per-node utilisation), node-failure test, concurrent-insert test (screenshots)
7. Challenges, limitations, conclusion
Appendix: how to run, repo link, team contributions
