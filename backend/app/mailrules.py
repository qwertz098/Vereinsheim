"""Pure rules of the module "mail" (no database, no network; tested on their own): address names, who may write to a
list (the Sieve script), DNS records, the autoconfig answer, back-off after errors.
"""

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape

from anyascii import anyascii

LOCAL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
ADDRESS_RE = re.compile(r"^[^@\s\"\\<>(),;:]+@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")
# RFC 2142: these must reach a person; Vereinsheim offers them as function addresses of the club's contact person
RESERVED = ("postmaster", "abuse")
BACKOFF_MINUTES = (5, 15, 60)  # after 1, 2, 3+ failed automatic syncs in a row
GERMAN = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def slug(name: str, sep: str = "-") -> str:
    """An address name from a name: German umlauts as ae/oe/ue/ss, other letters transliterated, everything else
    becomes `sep` (departments and groups "-", people "."). The web app makes its proposals the same way."""
    text = anyascii(unicodedata.normalize("NFC", name).translate(GERMAN)).lower()
    text = re.sub(r"[^a-z0-9]+", sep, text).strip(sep)
    return text[:64].strip(sep) or "x"


def valid_address(address: str) -> bool:
    return bool(ADDRESS_RE.match(address.strip().lower())) and len(address) <= 254


def base_address(address: str) -> tuple[str, str]:
    """(user without "+detail", domain) of an address, lower case: anna+x@a.example is anna@a.example."""
    local, _, domain = address.strip().lower().rpartition("@")
    return local.split("+", 1)[0], domain


def fingerprint(*parts: Any) -> str:
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:24]


def backoff_seconds(failures: int) -> int:
    """How long the automatic sync waits after `failures` failed runs in a row (0: none failed)."""
    if failures <= 0:
        return 0
    return BACKOFF_MINUTES[min(failures, len(BACKOFF_MINUTES)) - 1] * 60


# --- who may write to a list -----------------------------------------------------------------------------------------

def _q(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def sender_condition(address: str, own_domain: str) -> str:
    """A Sieve test that is true for mail from `address` (any "+detail"); an address of the club's own domain counts
    only when the sender signed in (otherwise anyone could put it as the envelope sender)."""
    user, domain = base_address(address)
    tests = [f"envelope :user \"from\" {_q(user)}", f"envelope :domain \"from\" {_q(domain)}"]
    if domain == own_domain:
        tests.append('not string :is "${env.authenticated_as}" ""')
    return f"allof({', '.join(tests)})"


REJECT = "550 5.7.1 This list accepts mail only from its allowed senders."


def list_script(domain: str, senders: dict[str, set[str]]) -> str:
    """The Sieve script that runs at RCPT TO: mail to a distribution list from anyone but its allowed senders is
    refused, also under the list's address with a "+detail" (the mail server delivers `list+x@` to the list).
    `senders`: list name -> allowed addresses. Sorted, so the same input gives the same text."""
    lines = ['require ["envelope", "reject", "subaddress", "variables"];',
             "# Made by Vereinsheim: who may write to which distribution list. Changes here are overwritten."]
    for local in sorted(senders):
        allowed = sorted({base_address(a) for a in senders[local] if valid_address(a)})
        rcpt = f'envelope :user "to" {_q(local)}, envelope :domain "to" {_q(domain)}'
        if allowed:
            tests = ", ".join(sender_condition(f"{u}@{d}", domain) for u, d in allowed)
            lines.append(f"if allof({rcpt}, not anyof({tests})) {{")
        else:
            lines.append(f"if allof({rcpt}) {{")
        lines += [f"  reject {_q(REJECT)};", "  stop;", "}"]
    return "\n".join(lines) + "\n"


# --- DNS -------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Record:
    type: str
    name: str
    value: str
    note: str  # key of the web app's explanation ("" none)


IP = "{ip}"  # placeholders the web app shows in the reader's language
PROVIDER = "{provider}"


def dns_records(domain: str, host: str, direct: bool) -> list[Record]:
    spf = "v=spf1 mx ~all" if direct else f"v=spf1 mx include:{PROVIDER} ~all"
    out = [
        Record("A/AAAA", host, IP, "mail.dns.notes.a"),
        Record("MX", domain, f"10 {host}.", "mail.dns.notes.mx"),
        Record("TXT", domain, spf, "mail.dns.notes.spfDirect" if direct else "mail.dns.notes.spfRelay"),
        Record("TXT", f"_dmarc.{domain}", f"v=DMARC1; p=none; rua=mailto:postmaster@{domain}", "mail.dns.notes.dmarc"),
        Record("CNAME", f"autoconfig.{domain}", f"{host}.", "mail.dns.notes.autoconfig"),
        Record("SRV", f"_imaps._tcp.{domain}", f"0 1 993 {host}.", ""),
        Record("SRV", f"_submissions._tcp.{domain}", f"0 1 465 {host}.", ""),
    ]
    if direct:
        out.append(Record("PTR", IP, f"{host}.", "mail.dns.notes.ptr"))
    return out


def autoconfig_xml(domain: str, host: str, club: str) -> str:
    d, h, c = escape(domain), escape(host), escape(club)
    server = """      <hostname>{h}</hostname>
      <port>{port}</port>
      <socketType>SSL</socketType>
      <authentication>password-cleartext</authentication>
      <username>%EMAILADDRESS%</username>"""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<clientConfig version="1.1">
  <emailProvider id="{d}">
    <domain>{d}</domain>
    <displayName>{c}</displayName>
    <incomingServer type="imap">
{server.format(h=h, port=993)}
    </incomingServer>
    <outgoingServer type="smtp">
{server.format(h=h, port=465)}
    </outgoingServer>
  </emailProvider>
</clientConfig>
"""
