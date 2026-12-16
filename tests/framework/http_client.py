"""BaseClient: sends HTTP requests to the API and records every request and response.

Each request is recorded in two places, so a failure can be understood without running
the test again:
- the log, which pytest shows when a test fails;
- the Allure report: each request is a step, with the request and response attached.

The service objects (AuthClient, AccountsClient, ...) are built on top of this class.
"""

import logging

import allure
import httpx

from framework import config

logger = logging.getLogger("api")


class BaseClient:
    def __init__(self, base_url=config.BASE_URL):
        self.http = httpx.Client(base_url=base_url, timeout=10)

    def request(self, method, path, token=None, **kwargs):
        """Send a request and return the response.

        It never raises on 4xx or 5xx: the tests check the status code themselves.
        token: an access token, sent as "Authorization: Bearer <token>".
        kwargs go to httpx, for example json={...}, params={...}, headers={...}.
        """
        if token is not None:
            kwargs["headers"] = {**kwargs.get("headers", {}), "Authorization": f"Bearer {token}"}
        # Without --alluredir, allure.step and allure.attach do nothing.
        with allure.step(f"{method} {path}"):
            response = self.http.request(method, path, **kwargs)
            # errors="replace": a test may send bytes that are not UTF-8 on purpose; show "?".
            details = "{} {}\nrequest body: {}\nresponse: {} {}".format(
                method,
                response.request.url,
                response.request.content.decode(errors="replace") or "(empty)",
                response.status_code,
                response.text,
            )
            logger.info(details)
            allure.attach(
                details,
                name=f"{method} {path} -> {response.status_code}",
                attachment_type=allure.attachment_type.TEXT,
            )
        return response

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)

    def delete(self, path, **kwargs):
        return self.request("DELETE", path, **kwargs)

    def close(self):
        self.http.close()
