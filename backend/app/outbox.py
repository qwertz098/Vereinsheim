"""The ways out: e-mail over SMTP (standard library) and WhatsApp over the Cloud API with the club's own number
(urllib, no extra dependency). Both are small classes the message job uses; tests replace `smtp_connect` and
`http_post` so nothing leaves the machine.

Errors are raised as `SendError` with a short technical reason for the message log; it never holds the password or
the access token.
"""

import json
import re
import smtplib
import ssl
import urllib.error
import urllib.request
from collections.abc import Callable
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Any, Protocol

TIMEOUT = 30
GRAPH_URL = "https://graph.facebook.com"


class SendError(Exception):
    """Sending to one recipient failed; `reason` goes into the log: an SMTP or HTTP status code, or one of the codes
    in `i18n.MESSAGES` (connection_failed, bad_address, ...). Never the server's own words (they may echo addresses or
    a banner), the password or the token. `fatal`: the next ones will fail too (wrong password, no connection, a
    template Meta refuses), so the job stops instead of trying everyone."""

    def __init__(self, reason: str, fatal: bool = False):
        super().__init__(reason)
        self.reason = reason[:120]
        self.fatal = fatal


# --- e-mail ----------------------------------------------------------------------------------------------------------

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class SmtpConfig(Protocol):
    @property
    def smtp_host(self) -> str: ...
    @property
    def smtp_port(self) -> int: ...
    @property
    def smtp_security(self) -> str: ...
    @property
    def smtp_user(self) -> str: ...


def _connect(cfg: SmtpConfig, password: str) -> smtplib.SMTP:
    if cfg.smtp_user and cfg.smtp_security == "none" and cfg.smtp_host.lower() not in LOCAL_HOSTS:
        raise SendError("smtp_cleartext_login", fatal=True)  # never send a password in clear over the network
    context = ssl.create_default_context()
    conn: smtplib.SMTP
    if cfg.smtp_security == "tls":
        conn = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=TIMEOUT, context=context)
    else:
        conn = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=TIMEOUT)
    try:
        conn.ehlo_or_helo_if_needed()  # send_message asks for SMTPUTF8 before it would greet the server itself
        if cfg.smtp_security == "starttls":
            conn.starttls(context=context)
        if cfg.smtp_user:
            conn.login(cfg.smtp_user, password)
    except BaseException:
        conn.close()  # the socket must not leak when TLS or the login fails
        raise
    return conn


# Replaced in tests: (settings, password) -> an object with send_message() and quit()
smtp_connect: Callable[[SmtpConfig, str], Any] = _connect

_ENHANCED = re.compile(r"^\d\.\d{1,3}\.\d{1,3}$")


def _code_of(code: int, raw: bytes | str) -> str:
    """"SMTP 550 5.1.1": the reply code and the enhanced status code, never the server's words."""
    text = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw)
    first = text.split(maxsplit=1)[0] if text.strip() else ""
    return f"SMTP {code} {first}" if _ENHANCED.match(first) else f"SMTP {code}"


def _smtp_reason(exc: BaseException) -> str:
    if isinstance(exc, SendError):
        return exc.reason
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        code, raw = next(iter(exc.recipients.values()), (0, b""))
        return _code_of(code, raw)
    if isinstance(exc, smtplib.SMTPResponseException):
        return _code_of(exc.smtp_code, exc.smtp_error)
    if isinstance(exc, smtplib.SMTPNotSupportedError):
        return "smtputf8_unsupported"
    if isinstance(exc, ssl.SSLError):
        return "tls_failed"
    return "connection_failed"


class Mailer:
    """One SMTP connection for a whole job, opened on first use and opened again after a broken connection, or when
    the server takes no more messages on this one (Stalwart: 10 per connection, "452 4.4.5" to the next)."""

    def __init__(self, cfg: SmtpConfig, password: str):
        self.cfg = cfg
        self.password = password
        self.conn: Any = None
        self.sent = 0  # on this connection

    def send(self, msg: EmailMessage) -> None:
        for attempt in (1, 2):
            try:
                if self.conn is None:
                    self.conn = smtp_connect(self.cfg, self.password)
                    self.sent = 0
                self.conn.send_message(msg)
                self.sent += 1
                return
            except SendError:
                self.close()
                raise
            except smtplib.SMTPAuthenticationError as exc:
                self.close()
                raise SendError(_smtp_reason(exc), fatal=True) from exc
            except smtplib.SMTPNotSupportedError as exc:
                # an address with a non-ASCII local part and a server without SMTPUTF8: only this recipient
                raise SendError(_smtp_reason(exc)) from exc
            except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError, smtplib.SMTPSenderRefused) as exc:
                code = next(iter(exc.recipients.values()), (0, b""))[0] \
                    if isinstance(exc, smtplib.SMTPRecipientsRefused) else exc.smtp_code
                if 400 <= code < 500 and self.sent and attempt == 1:
                    self.close()  # enough messages on this connection: this one was not taken, a new one takes it
                    continue
                # the sender refused, or the server is in trouble (4xx/5xx for the data of everyone): stop
                fatal = isinstance(exc, smtplib.SMTPSenderRefused) or (
                    isinstance(exc, smtplib.SMTPDataError) and code in (421, 451, 452, 554))
                raise SendError(_smtp_reason(exc), fatal=fatal) from exc
            except (smtplib.SMTPServerDisconnected, ConnectionError) as exc:
                self.close()
                if attempt == 2:
                    raise SendError(_smtp_reason(exc), fatal=True) from exc
            except (OSError, smtplib.SMTPException) as exc:
                self.close()
                raise SendError(_smtp_reason(exc), fatal=True) from exc

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.quit()
            except Exception:  # noqa: S110 - closing a broken connection may fail too
                pass
            self.conn = None


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def clean_line(text: str) -> str:
    """One line of text for a header or a name: control characters (line breaks above all) become spaces."""
    return " ".join(_CONTROL.sub(" ", text).split())


def address(raw: str) -> str:
    """An e-mail address ready for SMTP: the domain in its ASCII (IDNA) form; the local part stays as it is (a
    non-ASCII one needs a server with SMTPUTF8). SendError("bad_address") if it cannot be one."""
    local, at, domain = raw.strip().rpartition("@")
    if not at or not local or not domain or _CONTROL.search(raw) or any(c in raw for c in " <>,;\"\\"):
        raise SendError("bad_address")
    try:
        ascii_domain = domain.encode("idna").decode("ascii") if not domain.isascii() else domain
    except UnicodeError as exc:
        raise SendError("bad_address") from exc
    return f"{local}@{ascii_domain}"


def _address_header(name: str, addr: str) -> Address:
    local, _, domain = addr.rpartition("@")
    return Address(display_name=clean_line(name), username=local, domain=domain)


def email(sender: str, sender_name: str, to: str, to_name: str, subject: str, body: str,
          reply_to: str = "", headers: dict[str, str] | None = None,
          attachments: list[tuple[str, str, bytes]] | None = None, html: str = "",
          pictures: list[tuple[str, str, bytes]] | None = None) -> EmailMessage:
    """An e-mail (UTF-8, quoted-printable): plain text, with `html` also as HTML whose `pictures` (Content-ID, media
    type, bytes) travel inside the e-mail, so nothing is loaded from elsewhere. Names and subject are made single lines
    first; an address that cannot be used raises SendError("bad_address"). `attachments`: (file name, media type,
    bytes); pictures among them are marked inline, so mail programs show them below the text (the QR code of a payment
    request)."""
    msg = EmailMessage()
    sender_addr, to_addr = address(sender), address(to)
    msg["From"] = _address_header(sender_name, sender_addr)
    msg["To"] = _address_header(to_name, to_addr)
    msg["Subject"] = clean_line(subject)
    msg["Date"] = formatdate(localtime=False, usegmt=True)
    msg["Message-ID"] = make_msgid(domain=sender_addr.rpartition("@")[2] or None)
    if reply_to:
        msg["Reply-To"] = address(reply_to)
    for name, value in (headers or {}).items():
        msg[name] = clean_line(value)
    msg.set_content(body, cte="quoted-printable")
    if html:
        msg.add_alternative(html, subtype="html", cte="quoted-printable")
        shown = msg.get_body(("html",))
        assert shown is not None  # noqa: S101 - added just now
        for cid, media_type, data in pictures or []:
            maintype, _, subtype = media_type.partition("/")
            shown.add_related(data, maintype=maintype, subtype=subtype, cid=f"<{cid}>", disposition="inline",
                              filename=f"{cid.partition('@')[0]}.{subtype.replace('jpeg', 'jpg')}")
    for filename, media_type, data in attachments or []:
        maintype, _, subtype = media_type.partition("/")
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=clean_line(filename),
                           disposition="inline" if maintype == "image" else "attachment")
    return msg


# --- WhatsApp Cloud API ----------------------------------------------------------------------------------------------

def _post(url: str, token: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",  # noqa: S310 - fixed https URL
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}")
        except ValueError:
            return exc.code, {}


# Replaced in tests: (url, token, payload) -> (HTTP status, JSON answer)
http_post: Callable[[str, str, dict[str, Any]], tuple[int, dict[str, Any]]] = _post


def template_parameter(text: str) -> str:
    """Template parameters may hold no line breaks or tabs and no more than four spaces in a row (Meta's rule)."""
    flat = " · ".join(line.strip() for line in text.replace("\t", " ").splitlines() if line.strip())
    while "     " in flat:
        flat = flat.replace("     ", "    ")
    return flat


# The Graph API version the code is written and tested against; raised with releases of Vereinsheim. A stored
# setting overrides it only when an administrator sets one on purpose.
GRAPH_API_VERSION = "v27.0"  # Graph API v27, 2026-11-04
# Meta's error codes that hit every further recipient the same way: the template (missing, wrong language, wrong
# parameters), rate limits, the token or the account. https://developers.facebook.com/docs/whatsapp/cloud-api/support/error-codes
FATAL_WHATSAPP_CODES = frozenset({0, 3, 4, 10, 190, 200, 80007, 130429, 131000, 131005, 131031, 131042, 131048,
                                  131057, 132000, 132001, 132005, 132007, 132012, 132015, 132016, 133010})


class WhatsAppCloud:
    def __init__(self, phone_number_id: str, token: str, api_version: str = "", template: str = "",
                 template_language: str = ""):
        self.url = f"{GRAPH_URL}/{api_version or GRAPH_API_VERSION}/{phone_number_id}/messages"
        self.token = token
        self.template = template
        self.template_language = template_language

    def payload(self, to: str, text: str, lang: str) -> dict[str, Any]:
        base: dict[str, Any] = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to}
        if not self.template:
            return {**base, "type": "text", "text": {"preview_url": False, "body": text}}
        return {**base, "type": "template", "template": {
            "name": self.template,
            "language": {"code": self.template_language or lang or "en"},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": template_parameter(text)}]}],
        }}

    def send(self, to: str, text: str, lang: str) -> str:
        """Send; returns WhatsApp's message id."""
        try:
            status, answer = http_post(self.url, self.token, self.payload(to, text, lang))
        except OSError as exc:
            raise SendError("connection_failed", fatal=True) from exc
        except ValueError as exc:  # never its text: it may hold the token or the answer
            raise SendError(type(exc).__name__, fatal=True) from exc
        if 200 <= status < 300:
            messages = answer.get("messages") or [{}]
            return str(messages[0].get("id", ""))
        raw_err = answer.get("error")
        err: dict[str, Any] = raw_err if isinstance(raw_err, dict) else {}
        code = err.get("code", "") if isinstance(err.get("code", ""), int | str) else ""
        # Meta's own words are left out: they may repeat the number
        reason = f"WhatsApp {status} {code}".strip()
        fatal = status in (401, 403, 429) or status >= 500 or (isinstance(code, int) and code in FATAL_WHATSAPP_CODES)
        raise SendError(reason, fatal=fatal)
