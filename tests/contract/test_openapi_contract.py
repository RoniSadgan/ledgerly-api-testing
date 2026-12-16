"""Contract tests: does the API do what its OpenAPI spec (/openapi.json) says?

Three tests. The first two send requests and run the checks in CHECKS below:

- test_api_matches_its_openapi_spec: Schemathesis reads the spec and, for each of the 21
  operations, generates requests: valid ones, and invalid ones (wrong types, missing fields,
  values out of range). It runs once per operation (21 subtests).
- test_success_responses_match_the_spec: one hand-made flow with real data, for the success
  answers that generated requests with made-up ids cannot reach.
- test_every_documented_error_uses_the_standard_error_format: reads the spec itself.

The spec is the contract a client codes against. If the API sends a status or a body that the
spec does not describe, a client built from the spec breaks, even when the API "works".
"""

import pytest
import schemathesis
from hypothesis import settings
from schemathesis.checks import (
    content_type_conformance,
    negative_data_rejection,
    not_a_server_error,
    response_headers_conformance,
    response_schema_conformance,
    status_code_conformance,
)

from framework import config

pytestmark = pytest.mark.contract

# The checks Schemathesis runs on every response:
CHECKS = [
    not_a_server_error,  # never a 5xx
    status_code_conformance,  # the status is one the spec lists for this operation
    content_type_conformance,  # the Content-Type is the one the spec lists
    response_headers_conformance,  # headers the spec lists are present and valid
    response_schema_conformance,  # the body matches the schema of that status
    negative_data_rejection,  # a request that breaks the spec gets a 4xx, not a 2xx
]
# Not used: positive_data_acceptance ("every request that fits the spec gets a 2xx").
# The spec describes the format, not the business rules: an amount of "0" or a webhook URL
# with http:// fits the spec, and the API refuses them on purpose. See DECISIONS.md.


# How Schemathesis builds requests:
# - allow-extra-parameters: false. Do not add query parameters the spec does not list.
#   Like most APIs, Ledgerly ignores unknown query parameters, and OpenAPI allows that.
# - with-security-parameters: false. Do not make up an Authorization header; each test sends
#   a real token (below). Requests with no token or a bad one are tested in tests/authz and
#   tests/security.
SCHEMATHESIS_CONFIG = schemathesis.Config.from_dict(
    {"generation": {"allow-extra-parameters": False, "with-security-parameters": False}}
)


@pytest.fixture(scope="session")
def api_schema():
    """The spec, downloaded from the running API."""
    return schemathesis.openapi.from_url(
        f"{config.BASE_URL}/openapi.json", config=SCHEMATHESIS_CONFIG
    )


@pytest.fixture(scope="module")
def customer(factory):
    """One customer for all contract tests (Schemathesis runs many requests in one test)."""
    return factory.user()


schema = schemathesis.pytest.from_fixture("api_schema")


@schema.parametrize()
# max_examples: requests per operation (about 25 x 21 in all, a few seconds).
# deadline=None: a slow response is not a failure here; tests/api/response_time checks speed.
@settings(max_examples=25, deadline=None)
def test_api_matches_its_openapi_spec(case, admin, customer):
    """Generated requests to one operation get only documented, schema-valid responses, no 5xx."""
    # Log in as the role the endpoint is for, so the requests get past the token check.
    # The public endpoints ignore the token.
    user = admin if case.path.startswith("/admin") else customer
    case.call_and_validate(headers={"Authorization": f"Bearer {user.access_token}"}, checks=CHECKS)


def call_and_check(api_schema, method, path, token=None, **request):
    """Send one hand-made request through Schemathesis and run CHECKS on the response.

    request: path_parameters={...}, query={...}, body={...}, headers={...}
    """
    headers = request.pop("headers", {})
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    case = api_schema[path][method].Case(headers=headers, **request)
    return case.call_and_validate(checks=CHECKS)


def test_success_responses_match_the_spec(api_schema, factory, admin):
    """One real flow, login to logout: every success response is documented and fits its schema.

    The generated requests above use made-up ids, so they mostly get 404 and never reach the
    success answers of these 12 operations. Here every request uses real data.
    """
    customer = factory.user()
    other = factory.user()
    sender = factory.account(customer)
    receiver = factory.account(other)
    account = {"account_id": sender["id"]}

    login = call_and_check(
        api_schema,
        "POST",
        "/auth/login",
        body={"email": customer.email, "password": customer.password},
    )
    tokens = login.json()
    refresh_body = {"refresh_token": tokens["refresh_token"]}
    call_and_check(api_schema, "POST", "/auth/refresh", body=refresh_body)

    admin_token = admin.access_token
    path = "/admin/accounts/{account_id}"
    deposit = {"amount": "100.00"}
    call_and_check(
        api_schema, "POST", f"{path}/deposit", admin_token, path_parameters=account, body=deposit
    )
    call_and_check(api_schema, "POST", f"{path}/freeze", admin_token, path_parameters=account)
    call_and_check(api_schema, "POST", f"{path}/unfreeze", admin_token, path_parameters=account)
    call_and_check(
        api_schema, "GET", "/accounts/{account_id}", customer.access_token, path_parameters=account
    )

    transfer = call_and_check(
        api_schema,
        "POST",
        "/transfers",
        customer.access_token,
        headers={"Idempotency-Key": f"contract-{sender['id']}"},
        body={
            "from_account_id": sender["id"],
            "to_account_id": receiver["id"],
            "amount": "25.50",
            "description": "contract test",
        },
    )
    call_and_check(
        api_schema,
        "GET",
        "/transfers/{transfer_id}",
        customer.access_token,
        path_parameters={"transfer_id": transfer.json()["id"]},
    )
    call_and_check(
        api_schema,
        "GET",
        "/accounts/{account_id}/transactions",
        customer.access_token,
        path_parameters=account,
    )

    webhook = call_and_check(
        api_schema,
        "POST",
        "/webhooks",
        customer.access_token,
        body={"url": "https://example.com/hooks/ledgerly"},
    )
    call_and_check(
        api_schema,
        "DELETE",
        "/webhooks/{webhook_id}",
        customer.access_token,
        path_parameters={"webhook_id": webhook.json()["id"]},
    )

    call_and_check(api_schema, "POST", "/auth/logout", tokens["access_token"], body=refresh_body)


def test_every_documented_error_uses_the_standard_error_format(client):
    """In the spec, every 4xx and 5xx response has the standard error body, not FastAPI's own."""
    spec = client.get("/openapi.json").json()
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            for status, response in operation["responses"].items():
                if status.startswith(("4", "5")):
                    schema = response["content"]["application/json"]["schema"]
                    assert schema == {"$ref": "#/components/schemas/ErrorResponse"}, (
                        f"{method.upper()} {path} documents {status} with {schema}"
                    )
