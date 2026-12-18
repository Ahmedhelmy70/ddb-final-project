"""Integration tests against the running stack:  pytest tests/ -v"""
import uuid
from concurrent.futures import ThreadPoolExecutor
import requests

URL = "http://localhost:8000"


def new_account(balance="100.00"):
    r = requests.post(f"{URL}/accounts", json={"full_name": "T", "initial_balance": balance})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def transfer(src, dst, amount, key=None):
    return requests.post(f"{URL}/transfers", json={"from_account": src, "to_account": dst, "amount": amount},
                         headers={"Idempotency-Key": key or str(uuid.uuid4())})


def balance(acct):
    return float(requests.get(f"{URL}/accounts/{acct}").json()["balance"])


def test_transfer_moves_money():
    a, b = new_account(), new_account()
    assert transfer(a, b, "30.00").status_code == 201
    assert (balance(a), balance(b)) == (70.0, 130.0)


def test_idempotent_duplicate_applies_once():
    a, b = new_account(), new_account()
    key = str(uuid.uuid4())
    r1, r2 = transfer(a, b, "10.00", key), transfer(a, b, "10.00", key)
    assert r1.json()["id"] == r2.json()["id"] and r2.json()["duplicate"] is True
    assert balance(a) == 90.0


def test_insufficient_funds_rejected():
    a, b = new_account("5.00"), new_account()
    assert transfer(a, b, "50.00").status_code == 422
    assert balance(a) == 5.0


def test_concurrent_transfers_conserve_money():
    a, b = new_account("1000.00"), new_account("1000.00")
    with ThreadPoolExecutor(20) as ex:
        list(ex.map(lambda i: transfer(a, b, "1.00") if i % 2 else transfer(b, a, "1.00"), range(100)))
    assert balance(a) + balance(b) == 2000.0
    assert requests.get(f"{URL}/admin/invariant").json()["ok"]
