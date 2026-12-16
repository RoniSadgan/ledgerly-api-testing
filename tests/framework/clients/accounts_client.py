"""AccountsClient: the customer account endpoints."""

from framework.http_client import BaseClient


class AccountsClient(BaseClient):
    def create(self, token, currency):
        return self.post("/accounts", token=token, json={"currency": currency})

    def list(self, token):
        return self.get("/accounts", token=token)

    def get_one(self, token, account_id):
        return self.get(f"/accounts/{account_id}", token=token)

    def balance(self, token, account_id):
        """A shortcut for tests: only the balance string (like "10.50"), read as the given user."""
        response = self.get_one(token, account_id)
        assert response.status_code == 200, f"get account failed: {response.text}"
        return response.json()["balance"]

    def history(self, token, account_id, **params):
        """GET /accounts/{id}/transactions. params: page, page_size, direction, from_date,
        to_date, min_amount, max_amount, sort."""
        return self.get(f"/accounts/{account_id}/transactions", token=token, params=params)
