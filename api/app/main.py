"""Creates the Ledgerly app: the request id, the error handlers and the routes.

Start it with: uvicorn app.main:app
"""

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from app.auth import create_admin_user
from app.errors import register_error_handlers
from app.routes import accounts, admin, auth, health, transfers, webhooks


@asynccontextmanager
async def lifespan(app):
    """Code before "yield" runs once when the API starts."""
    create_admin_user()
    yield


app = FastAPI(
    title="Ledgerly",
    version="0.1.0",
    description="A small payments API, built as a system under test.",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """Give every request a new id and send it back in the X-Request-ID header.

    The same id is put in error bodies, so a client's bug report can be matched to the server log.
    """
    request.state.request_id = str(uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


register_error_handlers(app)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(admin.router)
app.include_router(transfers.router)
app.include_router(webhooks.router)
