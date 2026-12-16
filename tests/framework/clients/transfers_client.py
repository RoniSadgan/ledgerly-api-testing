"""TransfersClient: the /transfers endpoints."""

import uuid

from framework.http_client import BaseClient


class TransfersClient(BaseClient):
    def create(
        self, token, from_account_id, to_account_id, amount, description=None, idempotency_key=None
    ):
        """Send a transfer. amount: usually a string like "10.50".

        Every call gets a new Idempotency-Key unless the test passes one.
        For a request with no key or an odd body, call self.post(...) directly.
        """
        body = {
            "from_account_id": from_account_id,
            "to_account_id": to_account_id,
            "amount": amount,
        }
        if description is not None:
            body["description"] = description
        if idempotency_key is None:
            idempotency_key = str(uuid.uuid4())
        headers = {"Idempotency-Key": idempotency_key}
        return self.post("/transfers", token=token, json=body, headers=headers)

    def list(self, token, **params):
        """params: page, page_size. The body has next/prev/self links."""
        return self.get("/transfers", token=token, params=params)

    def get_one(self, token, transfer_id):
        return self.get(f"/transfers/{transfer_id}", token=token)
