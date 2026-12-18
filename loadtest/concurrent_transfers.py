"""Fire many concurrent transfers, then verify the money invariants.

  python loadtest/concurrent_transfers.py --total 5000 --workers 50
  python loadtest/concurrent_transfers.py --total 5000 --workers 50 --hot 5 --dup-rate 0.05

--hot N      : 90% of transfers touch only N "hot" accounts -> forces serialization conflicts/retries
--dup-rate p : re-send a fraction p of requests with the SAME Idempotency-Key (must not apply twice)
"""
import argparse, random, statistics, time, uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--total", type=int, default=2000)
    ap.add_argument("--workers", type=int, default=32)
    ap.add_argument("--hot", type=int, default=0)
    ap.add_argument("--dup-rate", type=float, default=0.0)
    a = ap.parse_args()

    accts = requests.get(f"{a.url}/accounts", params={"limit": 1000}).json()
    ids = [x["id"] for x in accts]
    before = requests.get(f"{a.url}/admin/invariant").json()
    hot = ids[: a.hot] if a.hot else []
    print(f"{len(ids)} accounts, total balance before = {before['total_balance']}")

    def pick():
        if hot and random.random() < 0.9:
            return random.sample(hot, 2) if len(hot) > 1 else [hot[0], random.choice(ids)]
        return random.sample(ids, 2)

    def one(_):
        src, dst = pick()
        key = str(uuid.uuid4())
        body = {"from_account": src, "to_account": dst, "amount": str(random.randint(1, 50))}
        t0 = time.perf_counter()
        codes = []
        sends = 2 if random.random() < a.dup_rate else 1
        for _ in range(sends):
            try:
                r = requests.post(f"{a.url}/transfers", json=body, headers={"Idempotency-Key": key}, timeout=60)
                codes.append(r.status_code)
            except requests.RequestException:
                codes.append(0)
        return codes, time.perf_counter() - t0

    t0 = time.perf_counter()
    with ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(one, range(a.total)))
    elapsed = time.perf_counter() - t0

    codes = Counter(c for cs, _ in results for c in cs)
    lat = sorted(l for _, l in results)
    print(f"\n{a.total} requests in {elapsed:.1f}s = {a.total/elapsed:.0f} req/s")
    print(f"status codes: {dict(codes)}   (201 ok, 422 insufficient funds, 0/5xx = failures)")
    print(f"latency p50={statistics.median(lat)*1000:.0f}ms p95={lat[int(len(lat)*.95)]*1000:.0f}ms max={lat[-1]*1000:.0f}ms")
    print("app stats:", requests.get(f"{a.url}/stats").json())

    after = requests.get(f"{a.url}/admin/invariant").json()
    print("invariants:", after)
    assert after["total_balance"] == before["total_balance"], "MONEY WAS CREATED OR DESTROYED!"
    assert after["ok"], "ledger/balance invariant violated"
    print("PASS: total money unchanged, ledger balanced, no negative balances")


if __name__ == "__main__":
    main()
