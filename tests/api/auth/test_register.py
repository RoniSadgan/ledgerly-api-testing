import uuid

import pytest

from framework.assertions import assert_error
from framework.factories import new_user_data
from framework.schemas.auth import UserProfile

pytestmark = pytest.mark.api


# --- Happy path ---


def test_register_returns_201_and_the_new_customer(auth_client):
    """A valid register request returns 201 and the new user's profile with role customer."""
    data = new_user_data()

    response = auth_client.register(data)

    assert response.status_code == 201
    profile = UserProfile.model_validate(response.json())
    assert profile.email == data["email"]
    assert profile.full_name == data["full_name"]
    assert profile.role == "customer"


def test_register_stores_email_in_lowercase(auth_client):
    """An email with capital letters is returned in lowercase."""
    data = new_user_data()
    data["email"] = data["email"].upper()

    response = auth_client.register(data)

    assert response.status_code == 201
    assert response.json()["email"] == data["email"].lower()


# --- Duplicates ---


def test_register_same_email_twice_returns_409(auth_client):
    """Registering an email that is already taken returns 409 EMAIL_TAKEN."""
    data = new_user_data()
    auth_client.register(data)

    response = auth_client.register({**new_user_data(), "email": data["email"]})

    assert_error(response, 409, "EMAIL_TAKEN")


def test_register_same_email_in_other_case_returns_409(auth_client):
    """Emails are unique without caring about case: USER@x.com is taken if user@x.com is."""
    data = new_user_data()
    auth_client.register(data)

    response = auth_client.register({**new_user_data(), "email": data["email"].upper()})

    assert_error(response, 409, "EMAIL_TAKEN")


# --- Email rules ---


@pytest.mark.parametrize(
    "email",
    [
        "not-an-email",
        "user@",
        "@example.com",
        "user@example",
        "user@@example.com",
        "user name@example.com",
        " user@example.com",
        "user@example.com\n",
        "",
    ],
    ids=[
        "no-at",
        "no-domain",
        "no-local-part",
        "no-dot-in-domain",
        "two-ats",
        "space-inside",
        "leading-space",
        "trailing-newline",
        "empty",
    ],
)
def test_register_rejects_invalid_email(auth_client, email):
    """An email that is not in the form name@domain.tld returns 400 VALIDATION_ERROR."""
    response = auth_client.register({**new_user_data(), "email": email})

    assert_error(response, 400, "VALIDATION_ERROR")


def email_of_length(length):
    """A new, unique email that is exactly `length` characters long."""
    unique = uuid.uuid4().hex
    domain = "@example.com"
    return "a" * (length - len(unique) - len(domain)) + unique + domain


def test_register_accepts_email_of_254_characters(auth_client):
    """An email of exactly 254 characters (the maximum) is accepted."""
    response = auth_client.register({**new_user_data(), "email": email_of_length(254)})

    assert response.status_code == 201
    assert len(response.json()["email"]) == 254


def test_register_rejects_email_of_255_characters(auth_client):
    """An email of 255 characters is one over the maximum and returns 400."""
    response = auth_client.register({**new_user_data(), "email": email_of_length(255)})

    assert_error(response, 400, "VALIDATION_ERROR")


# --- Password rules ---


@pytest.mark.parametrize(
    "password",
    ["Abcdef1", "a1" * 64 + "x"],
    ids=["7-chars", "129-chars"],
)
def test_register_rejects_password_outside_8_to_128_chars(auth_client, password):
    """A password one character shorter or longer than allowed returns 400."""
    response = auth_client.register({**new_user_data(), "password": password})

    assert_error(response, 400, "VALIDATION_ERROR")


@pytest.mark.parametrize(
    "password",
    ["Abcdef12", "a1" * 64],
    ids=["8-chars", "128-chars"],
)
def test_register_accepts_password_of_8_and_128_chars(auth_client, password):
    """Passwords of exactly the minimum and maximum length are accepted."""
    response = auth_client.register({**new_user_data(), "password": password})

    assert response.status_code == 201


@pytest.mark.parametrize(
    "password",
    ["abcdefgh", "12345678"],
    ids=["no-digit", "no-letter"],
)
def test_register_rejects_password_without_letter_and_digit(auth_client, password):
    """A password needs at least one letter and one digit; otherwise 400."""
    response = auth_client.register({**new_user_data(), "password": password})

    assert_error(response, 400, "VALIDATION_ERROR")


# --- Full name ---


def test_register_rejects_empty_full_name(auth_client):
    """An empty full_name returns 400."""
    response = auth_client.register({**new_user_data(), "full_name": ""})

    assert_error(response, 400, "VALIDATION_ERROR")


def test_register_full_name_max_100_chars(auth_client):
    """A full_name of 100 characters is accepted; 101 returns 400."""
    accepted = auth_client.register({**new_user_data(), "full_name": "x" * 100})
    rejected = auth_client.register({**new_user_data(), "full_name": "x" * 101})

    assert accepted.status_code == 201
    assert_error(rejected, 400, "VALIDATION_ERROR")


# --- Malformed requests ---


@pytest.mark.parametrize("missing_field", ["email", "password", "full_name"])
def test_register_rejects_missing_field(auth_client, missing_field):
    """Leaving out a required field returns 400."""
    body = new_user_data()
    del body[missing_field]

    response = auth_client.register(body)

    assert_error(response, 400, "VALIDATION_ERROR")


@pytest.mark.parametrize("field", ["email", "password", "full_name"])
def test_register_rejects_field_that_is_not_a_string(auth_client, field):
    """A number where a string is expected returns 400 (it is not turned into a string)."""
    response = auth_client.register({**new_user_data(), field: 12345678})

    assert_error(response, 400, "VALIDATION_ERROR")


def test_register_rejects_body_that_is_not_json(auth_client):
    """A body that is not valid JSON returns 400."""
    response = auth_client.post(
        "/auth/register", content="email=a@b.com", headers={"Content-Type": "application/json"}
    )

    assert_error(response, 400, "VALIDATION_ERROR")
