import pytest

from framework.assertions import assert_error
from framework.schemas.admin import UserPage

pytestmark = pytest.mark.api


def test_email_filter_finds_the_user(admin_client, admin, user):
    """email=<the user's email> returns that user, with no password hash in the response."""
    response = admin_client.users(admin.access_token, email=user.email)

    assert response.status_code == 200
    page = UserPage.model_validate(response.json())
    assert page.total == 1
    assert str(page.items[0].id) == user.id


def test_email_filter_matches_part_of_the_email_in_any_case(admin_client, admin, user):
    """The email filter matches a part of the email and ignores letter case."""
    part = user.email.split("@")[0].upper()

    page = admin_client.users(admin.access_token, email=part).json()

    assert [item["id"] for item in page["items"]] == [user.id]


@pytest.mark.parametrize("wildcard", ["%", "_"])
def test_email_filter_treats_sql_wildcards_as_plain_text(admin_client, admin, wildcard):
    """% and _ in the filter are plain characters, not SQL LIKE wildcards.

    No test user has % or _ in the email, so a correct filter finds nobody.
    """
    response = admin_client.users(admin.access_token, email=wildcard)

    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.authz
def test_customer_cannot_list_users(admin_client, user):
    """A customer calling GET /admin/users gets 403."""
    response = admin_client.users(user.access_token)

    assert_error(response, 403, "FORBIDDEN")
