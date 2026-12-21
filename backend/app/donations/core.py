"""Rules of the donations, shared by the commands: settings with the club's tax status, how long a notice allows
receipts, donors' names and addresses, numbering, money, retention.

Legal basis (decisions 2026-12-21, with sources): receipts follow the official samples (BMF-Schreiben vom 7. November
2013, § 50 Abs. 1 EStDV); a club may issue them only while its Freistellungsbescheid (or the Anlage zum
Körperschaftsteuerbescheid) is not older than five years, or its § 60a AO notice not older than three years, counted
to the day (§ 63 Abs. 5 AO); membership fees of a club that promotes sport are not deductible (§ 10b Abs. 1 Satz 8
EStG), so this module never certifies them; it keeps a copy of every receipt (§ 50 Abs. 7 EStDV) for the archive's
retention years (default 10, § 147 AO). No tax advice: the guide says so.
"""

from collections.abc import Iterable
from datetime import date
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import archive, filestore, modules, money
from .. import settings as club_settings
from ..commands import CommandError, Context, NotFound
from ..dates import parse, today
from ..i18n import message
from ..models import Member, StoredFile
from .models import DonDonation, DonDonor, DonReceipt, DonReceiptLine

MODULE = "donations"
TAG = "donations"
KEY = "donations"
NoticeKind = Literal["exemption", "60a"]
YEARS: dict[str, int] = {"exemption": 5, "60a": 3}  # § 63 Abs. 5 AO
# cents: up to 300 euros paid through a bank, the bank's confirmation and a slip made by the club (purpose, exemption,
# donation or fee) are proof enough (§ 50 Abs. 4 Satz 1 Nr. 2 EStDV)
SMALL_DONATION = 30000
BANK_WAYS = ("transfer", "debit")


class Facsimile(BaseModel):
    strokes: list[list[tuple[float, float]]] = []
    ratio: float = 3


class DonationSettings(BaseModel):
    issuer_name: str = ""  # empty: the club's name (Settings › Look)
    issuer_street: str = ""
    issuer_postcode: str = ""
    issuer_city: str = ""
    tax_office: str = ""  # "Musterstadt" (printed after "Finanzamtes")
    tax_number: str = ""
    notice_kind: NoticeKind = "exemption"  # Freistellungsbescheid / Anlage zum KSt-Bescheid, or § 60a AO notice
    notice_date: str | None = None
    notice_period: str = ""  # exemption: "für den letzten Veranlagungszeitraum …", e.g. "2022 bis 2024"
    purposes: str = ""  # completes "zur Förderung …": "des Sports (§ 52 Abs. 2 Satz 1 Nr. 21 AO)"
    purposes_60a: str = ""  # § 60a notice only: completes "Wir fördern nach unserer Satzung …": "den Sport (…)"
    fees_not_deductible: bool = True  # prints the line "nicht um einen Mitgliedsbeitrag" (sports clubs: always)
    place: str = ""  # place of issue; empty: the city
    signer_name: str = ""
    signer_role: str = ""
    machine: bool = False  # receipts of money donations made by machine (R 10b.1 Abs. 4 EStR)
    machine_notified_on: str | None = None  # the day the tax office was told
    facsimile: Facsimile | None = None  # the signature drawn once, printed on machine-made receipts
    warn_days: int = 180  # warn this long before the notice stops allowing receipts


def load_settings(s: Session) -> DonationSettings:
    return club_settings.load(s, KEY, DonationSettings)


def require(ctx: Context) -> None:
    modules.require(ctx, MODULE)


# --- the notice ------------------------------------------------------------------------------------------------------

def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def valid_until(cfg: DonationSettings) -> date | None:
    """The last day receipts may be issued under the notice: five years (exemption) or three years (§ 60a AO) after
    its date, to the day (§ 63 Abs. 5 AO)."""
    notice = parse(cfg.notice_date)
    return add_years(notice, YEARS[cfg.notice_kind]) if notice else None


def issuer_name(s: Session, cfg: DonationSettings) -> str:
    return cfg.issuer_name or club_settings.load(s, "look", club_settings.ClubLook).name


def place(cfg: DonationSettings) -> str:
    return cfg.place or cfg.issuer_city


def missing(s: Session, cfg: DonationSettings) -> list[str]:
    """What the receipts still need, as field keys (texts `don_field_<key>`)."""
    out = []
    if not issuer_name(s, cfg):
        out.append("issuer_name")
    if not (cfg.issuer_street and cfg.issuer_postcode and cfg.issuer_city):
        out.append("issuer_address")
    for key in ("tax_office", "tax_number", "notice_date", "purposes"):
        if not getattr(cfg, key):
            out.append(key)
    if cfg.notice_kind == "exemption" and not cfg.notice_period:
        out.append("notice_period")
    if cfg.notice_kind == "60a" and not cfg.purposes_60a:
        out.append("purposes_60a")
    return out


def check_can_issue(s: Session, cfg: DonationSettings, issued_on: date, lang: str) -> None:
    """Refuse a receipt on `issued_on`: data missing, currency not euro, notice too old or not yet made (on that
    day)."""
    if (code := club_settings.currency(s)) != "EUR":
        raise CommandError("don_currency", 409, code)
    if gaps := missing(s, cfg):
        raise CommandError("don_settings_incomplete", 409, ", ".join(message(f"don_field_{k}", lang) for k in gaps))
    until = valid_until(cfg)
    if until is not None and cfg.notice_date and issued_on > until:
        raise CommandError("don_notice_expired", 409, cfg.notice_date, until.isoformat())
    if cfg.notice_date and issued_on.isoformat() < cfg.notice_date:
        raise CommandError("don_issue_before_notice", 400, cfg.notice_date)
    if issued_on > today():
        raise CommandError("don_issue_future", 400)


def machine_ready(cfg: DonationSettings) -> bool:
    return cfg.machine and bool(cfg.machine_notified_on) and cfg.facsimile is not None and bool(cfg.facsimile.strokes)


# --- donors ----------------------------------------------------------------------------------------------------------

def donors(s: Session, ids: Iterable[int] | None = None) -> dict[int, tuple[DonDonor, Member | None]]:
    """Donors (default: all) with their members, in one query. While the caller holds the result, `donor_name` and
    `donor_address` find the member in the session and ask the database nothing."""
    q = select(DonDonor, Member).outerjoin(Member, Member.id == DonDonor.member_id).order_by(DonDonor.id)
    if ids is not None:
        q = q.where(DonDonor.id.in_(ids))
    return {d.id: (d, m) for d, m in s.execute(q)}


def donor_name(s: Session, d: DonDonor, lang: str = "de") -> str:
    if d.member_id is not None:
        m = s.get(Member, d.member_id)
        if m is not None:
            return f"{m.first_name} {m.last_name}".strip()
    if d.anonymised_on:
        return message("don_anonymised", lang)
    return d.name


def donor_address(s: Session, d: DonDonor) -> list[str]:
    """Street, postcode and city (and the country when it is not Germany), from the member while there is one."""
    src: Member | DonDonor = d
    if d.member_id is not None and (m := s.get(Member, d.member_id)) is not None:
        src = m
    lines = [src.street, f"{src.postcode} {src.city}".strip()]
    if src.country and src.country.upper() not in ("DE", "DEU", "DEUTSCHLAND", "GERMANY"):
        lines.append(src.country)
    return [x for x in lines if x]


def donor_for_member(s: Session, member_id: int) -> DonDonor:
    m = s.get(Member, member_id)
    if m is None:
        raise NotFound()
    d = s.scalar(select(DonDonor).where(DonDonor.member_id == member_id))
    if d is None:
        d = DonDonor(member_id=member_id)
        s.add(d)
        s.flush()
    return d


# --- receipts --------------------------------------------------------------------------------------------------------

def certified_by(s: Session, donation_ids: list[int]) -> dict[int, DonReceipt]:
    """The issued (not cancelled) receipt of each donation that has one."""
    if not donation_ids:
        return {}
    rows = s.execute(select(DonReceiptLine.donation_id, DonReceipt).join(
        DonReceipt, DonReceipt.id == DonReceiptLine.receipt_id).where(
        DonReceiptLine.donation_id.in_(donation_ids), DonReceipt.status == "issued"))
    return {int(did): r for did, r in rows if did is not None}


def check_not_certified(s: Session, donation: DonDonation) -> None:
    if (r := certified_by(s, [donation.id]).get(donation.id)) is not None:
        raise CommandError("don_certified", 409, r.number)


def next_number(s: Session, year: int) -> tuple[int, str]:
    """The next number of the year, without gaps (cancelled receipts keep theirs). The write lock of the request makes
    it safe; the database's UNIQUE (year, seq) guards it as well."""
    seq = (s.scalar(select(func.max(DonReceipt.seq)).where(DonReceipt.year == year)) or 0) + 1
    return seq, f"{year}-{seq:04d}"


def amount(s: Session, minor: int, lang: str, currency: str | None = None) -> str:
    return money.format_amount(minor, currency or club_settings.currency(s), lang)


# --- currency, deletion, retention -----------------------------------------------------------------------------------

@club_settings.on_currency_change
def currency_changing(s: Session, old: str, new: str) -> None:
    """The club's currency changes: refused once donations are recorded (receipts state their amounts)."""
    if s.scalar(select(DonDonation.id).limit(1)) is not None:
        raise CommandError("don_currency_locked", 409, old)


@archive.on_forget
def forget_member(s: Session, member_id: int) -> None:
    """A member deleted for good: a donor without donations goes; a donor with donations keeps the name and address
    of today (the receipts are records), marked forgotten, until the retention is over (`anonymise_due`)."""
    d = s.scalar(select(DonDonor).where(DonDonor.member_id == member_id))
    if d is None:
        return
    has = s.scalar(select(DonDonation.id).where(DonDonation.donor_id == d.id).limit(1)) is not None or \
        s.scalar(select(DonReceipt.id).where(DonReceipt.donor_id == d.id).limit(1)) is not None
    if not has:
        s.delete(d)
        s.flush()
        return
    m = s.get(Member, member_id)
    if m is not None:
        d.name = f"{m.first_name} {m.last_name}".strip()
        d.street, d.postcode, d.city, d.country = m.street, m.postcode, m.city, m.country
    d.member_id, d.forgotten_on = None, today().isoformat()
    s.flush()


def kept_until(year: int, years: int) -> date:
    """Records of a year are kept until the end of the year `years` later (31.12.2026 + 10 → 31.12.2036)."""
    return date(year + years, 12, 31)


def anonymise_due(s: Session, years: int, day: date) -> int:
    """After the retention (from the end of the year of issue or donation, the archive's years): a receipt loses its
    file, the donor's name and address and the reason of its cancellation (free text that may name somebody); a
    donation its note; a donor who is no member (external or deleted for good) and has nothing younger loses name,
    address and note. Amounts and numbers stay."""
    done = 0
    last_year = day.year - years - 1  # the newest year whose records are past `kept_until`
    for r in s.scalars(select(DonReceipt).where(DonReceipt.anonymised_on.is_(None), DonReceipt.year <= last_year)):
        if r.file_id is not None and (f := s.get(StoredFile, r.file_id)) is not None:
            r.file_id = None
            filestore.delete(s, f)
        r.donor_name = r.donor_address = r.cancel_reason = ""
        r.anonymised_on = day.isoformat()
        done += 1
    cutoff = f"{last_year}-12-31"
    for d in s.scalars(select(DonDonation).where(DonDonation.received_on <= cutoff, DonDonation.note != "")):
        d.note = ""
    for donor in s.scalars(select(DonDonor).where(DonDonor.member_id.is_(None), DonDonor.anonymised_on.is_(None))):
        newest = s.scalar(select(func.max(DonDonation.received_on)).where(DonDonation.donor_id == donor.id))
        receipt = s.scalar(select(func.max(DonReceipt.year)).where(DonReceipt.donor_id == donor.id))
        if (newest and newest > cutoff) or (receipt and receipt > last_year):
            continue
        if newest is None and receipt is None and donor.created_at[:4] > str(last_year):
            continue  # a new external donor without donations yet
        donor.name = donor.street = donor.postcode = donor.city = donor.country = donor.note = ""
        donor.anonymised_on = day.isoformat()
        done += 1
    return done


@archive.on_daily
def daily(s: Session, years: int, day: date) -> None:
    anonymise_due(s, years, day)
