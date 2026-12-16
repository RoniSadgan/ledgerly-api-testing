import pytest

from framework.assertions import assert_error
from framework.schemas.admin import AuditLogPage

pytestmark = pytest.mark.api


def audit_entries(admin_client, admin, account_id, **params):
    response = admin_client.audit_log(admin.access_token, account_id=account_id, **params)
    assert response.status_code == 200, response.text
    return AuditLogPage.model_validate(response.json())


def test_each_admin_action_writes_one_audit_entry(admin_client, factory, admin, user):
    """A deposit, a freeze and an unfreeze give exactly three entries, newest first."""
    account = factory.account(user)
    admin_client.deposit(admin.access_token, account["id"], "3.00")
    admin_client.freeze(admin.access_token, account["id"])
    admin_client.unfreeze(admin.access_token, account["id"])

    page = audit_entries(admin_client, admin, account["id"])

    assert page.total == 3
    assert [entry.action for entry in page.items] == [
        "account.unfreeze",
        "account.freeze",
        "account.deposit",
    ]
    assert all(str(entry.actor_user_id) == admin.id for entry in page.items)


def test_deposit_audit_entry_has_amount_and_transaction(admin_client, factory, admin, user):
    """The deposit's audit entry records the amount and the transaction id."""
    account = factory.account(user)
    transaction = admin_client.deposit(admin.access_token, account["id"], "12.30").json()

    entry = audit_entries(admin_client, admin, account["id"]).items[0]

    assert entry.details == {"amount": "12.30", "transaction_id": transaction["id"]}


def test_failed_deposit_writes_no_audit_entry(admin_client, factory, admin, user):
    """A rejected deposit (frozen account) adds no deposit entry to the audit log."""
    account = factory.account(user)
    admin_client.freeze(admin.access_token, account["id"])
    admin_client.deposit(admin.access_token, account["id"], "1.00")

    page = audit_entries(admin_client, admin, account["id"])

    assert [entry.action for entry in page.items] == ["account.freeze"]


def test_filter_by_action(admin_client, factory, admin, user):
    """action=account.freeze returns only freeze entries."""
    account = factory.account(user)
    admin_client.deposit(admin.access_token, account["id"], "1.00")
    admin_client.freeze(admin.access_token, account["id"])

    page = audit_entries(admin_client, admin, account["id"], action="account.freeze")

    assert page.total == 1
    assert page.items[0].action == "account.freeze"


def test_filter_by_account_shows_only_that_account(admin_client, factory, admin, user):
    """account_id=X returns entries for account X only, not for the user's other accounts."""
    usd = factory.account(user, "USD")
    eur = factory.account(user, "EUR")
    admin_client.freeze(admin.access_token, usd["id"])
    admin_client.freeze(admin.access_token, eur["id"])

    page = audit_entries(admin_client, admin, usd["id"])

    assert [str(entry.account_id) for entry in page.items] == [usd["id"]]


def test_pagination_splits_entries_and_keeps_total(admin_client, factory, admin, user):
    """With 3 entries and page_size=2: page 1 has 2, page 2 has 1, page 3 has none; total is 3."""
    account = factory.account(user)
    for _ in range(3):
        admin_client.freeze(admin.access_token, account["id"])

    pages = [
        audit_entries(admin_client, admin, account["id"], page_size=2, page=n) for n in (1, 2, 3)
    ]

    assert [len(page.items) for page in pages] == [2, 1, 0]
    assert [page.total for page in pages] == [3, 3, 3]
    ids = [entry.id for page in pages for entry in page.items]
    assert len(set(ids)) == 3


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page_size": 0},
        {"page_size": 101},
        {"action": "account.delete"},
        {"account_id": "x"},
    ],
    ids=["page-0", "page-size-0", "page-size-101", "unknown-action", "account-id-not-uuid"],
)
def test_audit_log_rejects_invalid_query(admin_client, admin, params):
    """Out-of-range paging values and unknown filter values return 400."""
    response = admin_client.audit_log(admin.access_token, **params)

    assert_error(response, 400, "VALIDATION_ERROR")


def test_audit_log_page_size_100_is_allowed(admin_client, admin):
    """page_size=100, the maximum, is accepted."""
    response = admin_client.audit_log(admin.access_token, page_size=100)

    assert response.status_code == 200
    assert response.json()["page_size"] == 100


@pytest.mark.authz
def test_customer_cannot_read_audit_log(admin_client, user):
    """A customer calling GET /admin/audit-log gets 403."""
    response = admin_client.audit_log(user.access_token)

    assert_error(response, 403, "FORBIDDEN")
