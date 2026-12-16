"""AccountsClient: the customer account endpoints."""

from framework.http_client import BaseClient


class AccountsClient(BaseClient):
    def create(self, token, currency):
        return self.post("/accounts", token=token, json={"currency": currency})

    def list(self, token):
        return self.get("/accounts", token=token)

    def get_one(self, token, account_id):
        return self.get(f"/accounts/{account_id}", token=token)
