#!/bin/sh
# Evidence that ALL nodes are used. Run before/after a load test and screenshot for the report.
SQL="docker compose exec -T roach1 ./cockroach sql --insecure --host=roach1:26257 -d bank"
echo "== node liveness =="
$SQL -e "SELECT node_id, address, is_live FROM crdb_internal.gossip_nodes ORDER BY node_id;"
echo "== leaseholders per node (accounts table) =="
$SQL -e "SELECT lease_holder AS node_id, count(*) AS ranges FROM [SHOW RANGES FROM TABLE accounts] GROUP BY 1 ORDER BY 1;"
echo "== SQL statements executed per gateway node =="
$SQL -e "SELECT node_id, sum(count)::INT AS statements FROM crdb_internal.node_statement_statistics GROUP BY node_id ORDER BY node_id;"
