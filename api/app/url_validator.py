"""Checks a webhook URL before it is saved, to block SSRF.

SSRF (server-side request forgery): an attacker gives the server a URL that points inside
the server's own network, such as https://169.254.169.254/ (the cloud metadata service,
which can hand out cloud passwords) or https://localhost/admin. If the server later calls
that URL, it does the attacker's request from the inside.

The checks look at the URL text only. The hostname is not looked up in DNS, so a public
name that points to a private IP is not caught (a known limitation, see docs/DECISIONS.md).
"""

import ipaddress
import re
from urllib.parse import urlsplit

from app import bugs

MAX_URL_LENGTH = 2048

BLOCKED_HOSTNAMES = {"localhost", "metadata.google.internal"}

# PLANTED BUG B14: the private range 172.16.0.0/12 is written as /16, so 172.17.0.0 to
# 172.31.255.255 (for example 172.20.0.1) are not blocked.
if bugs.B14_PRIVATE_RANGE_172_TOO_SMALL:
    PRIVATE_172 = ipaddress.ip_network("172.16.0.0/16")
else:
    PRIVATE_172 = ipaddress.ip_network("172.16.0.0/12")

# IP ranges a webhook must never point to. Each range is written out, so the list can be read
# and tested one line at a time.
BLOCKED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),  # "this network"; 0.0.0.0 is the unspecified address
    ipaddress.ip_network("10.0.0.0/8"),  # private
    ipaddress.ip_network("127.0.0.0/8"),  # loopback (this machine)
    ipaddress.ip_network("169.254.0.0/16"),  # link-local, includes 169.254.169.254 (metadata)
    PRIVATE_172,  # private: 172.16.0.0 to 172.31.255.255
    ipaddress.ip_network("192.168.0.0/16"),  # private
    ipaddress.ip_network("::/128"),  # IPv6 unspecified
    ipaddress.ip_network("::1/128"),  # IPv6 loopback
    ipaddress.ip_network("fc00::/7"),  # IPv6 private (unique local)
    ipaddress.ip_network("fe80::/10"),  # IPv6 link-local
]

# A last part of the host made only of digits, or "0x" and hex digits, means the host is
# read as an IPv4 address by browsers and HTTP libraries: 2130706433 and 0x7f000001 both
# mean 127.0.0.1. No real domain ends like this (top-level domains are letters).
NUMBER_LABEL = re.compile(r"[0-9]+|0x[0-9a-f]*")

# Allowed characters in a hostname: plain ASCII letters (already lowercase here), digits,
# dots and hyphens. This blocks tricks like full-width digits or %-encoded hosts.
HOSTNAME_CHARACTERS = re.compile(r"[a-z0-9.-]+")


def check_ip(ip):
    """Raise ValueError if the IP address is in a blocked range."""
    # ::ffff:127.0.0.1 is 127.0.0.1 written as IPv6. Check the IPv4 address inside it.
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    for network in BLOCKED_NETWORKS:
        if ip in network:
            raise ValueError(f"the address {ip} is in the blocked range {network}")


def validate_webhook_url(url):
    """Return None if the URL is safe to save. Raise ValueError with the reason if not.

    The checks run in a fixed order; the first one that fails gives the reason.
    """
    # Checked on the raw text: urlsplit silently removes tabs and newlines.
    if len(url) > MAX_URL_LENGTH:
        raise ValueError(f"must be at most {MAX_URL_LENGTH} characters")
    if any(char.isspace() or not char.isprintable() for char in url):
        raise ValueError("must not contain spaces or control characters")

    try:
        parts = urlsplit(url)
        port = parts.port  # reading the port raises ValueError if it is not a number 0-65535
    except ValueError:
        raise ValueError("is not a valid URL") from None

    # urlsplit returns the scheme and the hostname in lowercase.
    if parts.scheme != "https":
        raise ValueError("the scheme must be https")
    if "@" in parts.netloc:
        raise ValueError("must not contain a username or password")
    if port is not None and port != 443:
        raise ValueError("the port must be 443 or left out")
    if not parts.hostname:
        raise ValueError("must have a host")

    # "localhost." with a trailing dot is the same host as "localhost".
    host = parts.hostname.rstrip(".")

    # An IPv6 address, written in brackets in the URL: https://[::1]/
    # urlsplit has already checked that the text in brackets is a valid IPv6 address.
    if ":" in host:
        check_ip(ipaddress.IPv6Address(host))
        return

    if not HOSTNAME_CHARACTERS.fullmatch(host):
        raise ValueError("the host may only contain letters a-z, digits, dots and hyphens")
    if host in BLOCKED_HOSTNAMES or host.endswith(".localhost"):
        raise ValueError(f"the host {host} is not allowed")

    # A host that ends in a number is an IPv4 address. Only the plain form is accepted
    # (four numbers 0-255, no leading zeros), so number tricks cannot hide a blocked IP.
    last_label = host.split(".")[-1]
    if NUMBER_LABEL.fullmatch(last_label):
        try:
            ip = ipaddress.IPv4Address(host)
        except ValueError:
            raise ValueError(
                "an IP address must be written as four numbers, like 8.8.8.8"
            ) from None
        check_ip(ip)
