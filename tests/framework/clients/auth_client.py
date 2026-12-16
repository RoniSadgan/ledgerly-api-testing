"""AuthClient: the auth endpoints and GET /users/me.

Each method sends one request and returns the raw response; the test checks it.
For a request body the methods do not support (a missing or extra field),
call self.post(...) directly.
"""

from framework.http_client import BaseClient


class AuthClient(BaseClient):
    def register(self, body):
        """body: a dict, usually from factories.new_user_data(), changed by the test."""
        return self.post("/auth/register", json=body)

    def login(self, email, password):
        return self.post("/auth/login", json={"email": email, "password": password})

    def refresh(self, refresh_token):
        return self.post("/auth/refresh", json={"refresh_token": refresh_token})

    def logout(self, access_token, refresh_token):
        return self.post("/auth/logout", token=access_token, json={"refresh_token": refresh_token})

    def me(self, access_token):
        return self.get("/users/me", token=access_token)
