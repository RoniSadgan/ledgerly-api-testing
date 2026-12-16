"""WebhooksClient: the /webhooks endpoints."""

from framework.http_client import BaseClient


class WebhooksClient(BaseClient):
    def create(self, token, url):
        return self.post("/webhooks", token=token, json={"url": url})

    def list(self, token):
        return self.get("/webhooks", token=token)

    def delete_one(self, token, webhook_id):
        return self.delete(f"/webhooks/{webhook_id}", token=token)
