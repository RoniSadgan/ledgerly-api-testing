"""AdminClient: the /admin endpoints. The tests pass the admin's (or, for negative tests,
a customer's) access token to every method."""

from framework.http_client import BaseClient


class AdminClient(BaseClient):
    def deposit(self, token, account_id, amount):
        """amount: usually a string like "10.50"; tests also send wrong types on purpose."""
        return self.post(
            f"/admin/accounts/{account_id}/deposit", token=token, json={"amount": amount}
        )

    def freeze(self, token, account_id):
        return self.post(f"/admin/accounts/{account_id}/freeze", token=token)

    def unfreeze(self, token, account_id):
        return self.post(f"/admin/accounts/{account_id}/unfreeze", token=token)

    def users(self, token, **params):
        """params: page, page_size, email."""
        return self.get("/admin/users", token=token, params=params)

    def audit_log(self, token, **params):
        """params: page, page_size, action, account_id."""
        return self.get("/admin/audit-log", token=token, params=params)
