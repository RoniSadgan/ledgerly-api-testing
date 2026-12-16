"""Unit tests of the webhook URL validator (app/url_validator.py).

Every rejected URL also checks the reason, so each test proves which rule caught it,
not only that something did.
"""

import pytest

from app.url_validator import BLOCKED_NETWORKS, validate_webhook_url

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "https://example.com/hooks/ledgerly?token=abc&x=1#part",
        "https://hooks.example.co.uk/a-b_c/%20encoded",
        "https://example.com:443/port-443",
        "HTTPS://Example.COM/upper-case",
        "https://example.com./trailing-dot",
        "https://8.8.8.8/public-ipv4",
        "https://[2001:4860:4860::8888]/public-ipv6",
        "https://172.32.0.1/just-outside-172.16-12",
        "https://192.169.0.1/just-outside-192.168-16",
        "https://my-localhost.com/name-that-contains-localhost",
        "https://xn--bcher-kva.example/punycode",
        "https://example.com/" + "a" * (2048 - len("https://example.com/")),
    ],
    ids=[
        "plain",
        "path-query-fragment",
        "subdomains-and-encoded-path",
        "port-443",
        "upper-case-scheme-and-host",
        "trailing-dot",
        "public-ipv4",
        "public-ipv6",
        "172.32-just-outside-private",
        "192.169-just-outside-private",
        "localhost-inside-a-longer-name",
        "punycode",
        "exactly-2048-chars",
    ],
)
def test_normal_public_urls_pass(url):
    """Normal public https URLs are accepted, including the edges of each rule."""
    assert validate_webhook_url(url) is None


def test_url_one_character_over_the_maximum_is_rejected():
    """A URL of 2049 characters is rejected (2048 is the maximum)."""
    url = "https://example.com/" + "a" * (2049 - len("https://example.com/"))

    with pytest.raises(ValueError, match="at most 2048 characters"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://exa mple.com/",
        "https://example.com/a b",
        "https://exa\tmple.com/",
        "https://e\x00.com",
    ],
    ids=["space-in-host", "space-in-path", "tab-removed-by-urlsplit", "null-byte"],
)
def test_spaces_and_control_characters_are_rejected(url):
    """Spaces, tabs and control characters are rejected, even where the URL parser drops them."""
    with pytest.raises(ValueError, match="spaces or control characters"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/",
        "ftp://example.com/",
        "file:///etc/passwd",
        "gopher://example.com/",
        "",
    ],
    ids=["http", "ftp", "file", "gopher", "empty"],
)
def test_scheme_other_than_https_is_rejected(url):
    """Only https is allowed: http, file, gopher and an empty URL are rejected."""
    with pytest.raises(ValueError, match="scheme must be https"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://user:pass@example.com/",
        "https://user@example.com/",
        "https://@example.com/",
        "https://example.com@127.0.0.1/",
    ],
    ids=["user-and-password", "user-only", "empty-user", "public-name-as-user"],
)
def test_username_or_password_is_rejected(url):
    """Any user part (the text before @) is rejected, including the trick that hides the real
    host after a public-looking name."""
    with pytest.raises(ValueError, match="username or password"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url",
    ["https://example.com:80/", "https://example.com:8443/", "https://example.com:0/"],
    ids=["port-80", "port-8443", "port-0"],
)
def test_port_other_than_443_is_rejected(url):
    """Ports other than 443 are rejected, so a webhook cannot reach other services."""
    with pytest.raises(ValueError, match="port must be 443"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com:99999/",
        "https://example.com:abc/",
        "https://[::1/",
        "https://[::1::2]/",
    ],
    ids=["port-too-big", "port-not-a-number", "unclosed-ipv6-bracket", "invalid-ipv6"],
)
def test_url_that_cannot_be_parsed_is_rejected(url):
    """A URL the parser cannot read (bad port, bad IPv6 in brackets) is rejected, not a crash."""
    with pytest.raises(ValueError, match="not a valid URL"):
        validate_webhook_url(url)


def test_url_with_no_host_is_rejected():
    """https:///path has no host and is rejected."""
    with pytest.raises(ValueError, match="must have a host"):
        validate_webhook_url("https:///path")


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost/",
        "https://LocalHost/",
        "https://localhost./",
        "https://localhost../",
        "https://api.localhost/",
        "https://metadata.google.internal/computeMetadata/v1/",
        "https://METADATA.google.internal./",
    ],
    ids=[
        "localhost",
        "mixed-case",
        "trailing-dot",
        "two-trailing-dots",
        "subdomain-of-localhost",
        "gcp-metadata",
        "gcp-metadata-upper-case-and-dot",
    ],
)
def test_blocked_hostnames_are_rejected(url):
    """localhost and the cloud metadata name are rejected in any letter case, with a trailing dot,
    and *.localhost too."""
    with pytest.raises(ValueError, match="is not allowed"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url",
    ["https://１２７.0.0.1/", "https://%31%32%37.0.0.1/", "https://exa_mple.com/"],
    ids=["full-width-digits", "percent-encoded-host", "underscore"],
)
def test_host_with_unusual_characters_is_rejected(url):
    """Only a-z, digits, dots and hyphens are allowed in a hostname. Some URL libraries turn
    full-width or %-encoded digits into 127.0.0.1."""
    with pytest.raises(ValueError, match="may only contain"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url, blocked_range",
    [
        ("https://10.0.0.1/", "10.0.0.0/8"),
        ("https://10.255.255.255/", "10.0.0.0/8"),
        ("https://172.16.0.1/", "172.16.0.0/12"),
        ("https://172.20.0.1/", "172.16.0.0/12"),
        ("https://172.31.255.255/", "172.16.0.0/12"),
        ("https://192.168.1.1/", "192.168.0.0/16"),
        ("https://127.0.0.1/", "127.0.0.0/8"),
        ("https://127.255.255.254/", "127.0.0.0/8"),
        ("https://169.254.169.254/latest/meta-data/", "169.254.0.0/16"),
        ("https://0.0.0.0/", "0.0.0.0/8"),
    ],
    ids=[
        "10-start",
        "10-end",
        "172.16-start",
        "172.20-middle",
        "172.31-end",
        "192.168",
        "loopback",
        "loopback-end",
        "aws-metadata",
        "unspecified",
    ],
)
def test_private_and_special_ipv4_addresses_are_rejected(url, blocked_range):
    """Private, loopback, link-local (cloud metadata) and unspecified IPv4 addresses are rejected,
    including the first and last address of a range."""
    with pytest.raises(ValueError, match=f"blocked range {blocked_range}"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url, blocked_range",
    [
        ("https://[::1]/", "::1/128"),
        ("https://[::]/", "::/128"),
        ("https://[fc00::1]/", "fc00::/7"),
        ("https://[fd12:3456::1]/", "fc00::/7"),
        ("https://[fe80::1]/", "fe80::/10"),
        ("https://[fe80::1%25eth0]/", "fe80::/10"),
        ("https://[::ffff:127.0.0.1]/", "127.0.0.0/8"),
        ("https://[::ffff:a9fe:a9fe]/", "169.254.0.0/16"),
    ],
    ids=[
        "loopback",
        "unspecified",
        "unique-local-fc",
        "unique-local-fd",
        "link-local",
        "link-local-with-zone",
        "ipv4-mapped-loopback",
        "ipv4-mapped-metadata-in-hex",
    ],
)
def test_private_and_special_ipv6_addresses_are_rejected(url, blocked_range):
    """Loopback, unspecified, private and link-local IPv6 addresses are rejected, and so is an
    IPv4 address hidden inside IPv6 (::ffff:127.0.0.1)."""
    with pytest.raises(ValueError, match=f"blocked range {blocked_range}"):
        validate_webhook_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://2130706433/",
        "https://0x7f000001/",
        "https://0177.0.0.1/",
        "https://0x7f.0.0.1/",
        "https://127.1/",
        "https://017700000001/",
        "https://1.2.3.4.5/",
        "https://example.123/",
    ],
    ids=[
        "decimal",
        "hex",
        "octal-first-part",
        "hex-first-part",
        "short-form",
        "octal-whole",
        "five-parts",
        "name-ending-in-a-number",
    ],
)
def test_number_tricks_for_an_ip_are_rejected(url):
    """Hosts that HTTP libraries read as an IPv4 address in an unusual form (decimal, hex, octal,
    short) are rejected: they can all mean 127.0.0.1."""
    with pytest.raises(ValueError, match="four numbers"):
        validate_webhook_url(url)


def test_no_blocked_range_contains_a_public_address():
    """A check of the list itself: no blocked range is public internet space."""
    for network in BLOCKED_NETWORKS:
        assert not network.is_global, f"{network} is a public range"
