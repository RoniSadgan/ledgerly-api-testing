"""Mass assignment: sending fields the client must not control, hoping the API saves them."""

import pytest

from framework.assertions import assert_error
from framework.factories import new_user_data

pytestmark = pytest.mark.security


@pytest.mark.parametrize(
    "extra_field",
    [{"role": "admin"}, {"id": "00000000-0000-0000-0000-000000000001"}, {"password_hash": "x"}],
    ids=["role", "id", "password_hash"],
)
def test_register_rejects_fields_the_client_must_not_set(auth_client, db, extra_field):
    """Register with role, id or password_hash returns 400, and no user is created."""
    data = new_user_data()

    response = auth_client.register({**data, **extra_field})

    assert_error(response, 400, "VALIDATION_ERROR")
    assert db.get_user_by_email(data["email"]) is None
