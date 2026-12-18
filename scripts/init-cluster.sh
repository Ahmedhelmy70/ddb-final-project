#!/bin/sh
# Runs inside the "init" container. Idempotent: safe to re-run.
H="--insecure --host=roach1:26257"
echo "[init] initialising cluster (ignored if already initialised)"
until /cockroach/cockroach init $H 2>/tmp/init.err || grep -q "already been initialized" /tmp/init.err; do
  echo "[init] waiting for roach1..."; sleep 2
done
until /cockroach/cockroach sql $H -e "SELECT 1" >/dev/null 2>&1; do echo "[init] waiting for SQL..."; sleep 2; done
for f in /db/01_schema.sql /db/02_seed.sql /db/03_split_scatter.sql; do
  echo "[init] applying $f"
  /cockroach/cockroach sql $H < "$f" || exit 1
done
echo "[init] done"
