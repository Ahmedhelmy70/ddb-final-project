"""Locust UI load test:  locust -f loadtest/locustfile.py --host http://localhost:8000
Open http://localhost:8089 . Good for screenshots in the report."""
import random, uuid
from locust import HttpUser, task, between


class Customer(HttpUser):
    wait_time = between(0.0, 0.2)

    def on_start(self):
        self.ids = [a["id"] for a in self.client.get("/accounts?limit=1000").json()]

    @task(10)
    def transfer(self):
        src, dst = random.sample(self.ids, 2)
        self.client.post("/transfers",
                         json={"from_account": src, "to_account": dst, "amount": str(random.randint(1, 50))},
                         headers={"Idempotency-Key": str(uuid.uuid4())},
                         name="POST /transfers")

    @task(3)
    def balance(self):
        self.client.get(f"/accounts/{random.choice(self.ids)}", name="GET /accounts/:id")

    @task(1)
    def health(self):
        self.client.get("/health")
