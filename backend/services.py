"""The rules of Amana: who may do what, how a status is computed, what is logged."""

import hashlib
import json
import secrets
from datetime import datetime
from functools import wraps
from zoneinfo import ZoneInfo

from flask_jwt_extended import get_jwt, get_jwt_identity, verify_jwt_in_request
from flask_smorest import abort
from sqlalchemy import and_, case, func, select

from .extensions import db
from .models import Campaign, Check, Collection, Expense, HistoryEntry, Receipt, User, utcnow

FIRST_HASH = "0" * 64
CASH_LIMIT_MILLIMES = 500_000  # 500 TND, decree-law 2011-88, article 38


def today():
    """The date in Tunis, because deadlines are Tunisian dates."""
    return datetime.now(ZoneInfo("Africa/Tunis")).date()


# --- Who is calling -----------------------------------------------------------


def login_required(*roles):
    """Require a valid access token and, when roles are given, one of those roles."""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            role = current_role()
            if roles and role not in roles:
                abort(403, message=f"This needs the role: {' or '.join(roles)}. Yours is {role}.")
            return view(*args, **kwargs)

        return wrapper

    return decorator


def current_role():
    if get_jwt().get("role") == "agent":
        return "agent"
    return current_user().role


def current_user():
    """The logged-in person, read from the database on every request."""
    identity = get_jwt_identity()
    user = db.session.get(User, int(identity)) if identity and identity.isdigit() else None
    if user is None:
        abort(401, message="This account no longer exists.")
    return user


def optional_user():
    """The logged-in person, or None for a visitor."""
    verify_jwt_in_request(optional=True)
    if get_jwt_identity() is None or get_jwt().get("role") == "agent":
        return None
    return current_user()


# --- Money and status ---------------------------------------------------------


def campaign_query():
    """Campaigns with their totals and status.

    Totals are never stored: they are summed from the rows each time, so they
    cannot disagree with the rows. The status is computed too, so a campaign
    becomes overdue on the right day without a scheduled job.
    """

    def total(column, *conditions):
        return (
            select(func.coalesce(func.sum(column), 0))
            .where(*conditions)
            .correlate(Campaign)
            .scalar_subquery()
        )

    live_collection = and_(Collection.campaign_id == Campaign.id, Collection.voided_at.is_(None))
    live_expense = and_(Expense.campaign_id == Campaign.id, Expense.voided_at.is_(None))
    has_accepted_receipt = (
        select(Receipt.id)
        .where(Receipt.expense_id == Expense.id, Receipt.state == "accepted")
        .correlate(Expense)
        .exists()
    )

    collected = total(Collection.amount_millimes, live_collection)
    confirmed = total(Collection.amount_millimes, live_collection, Collection.confirmed_at.isnot(None))
    spent = total(Expense.amount_millimes, live_expense)
    proven = total(Expense.amount_millimes, live_expense, has_accepted_receipt)
    declared = select(Collection.id).where(live_collection).correlate(Campaign).exists()

    now = today()
    all_proven = and_(declared, collected == proven)
    status = case(
        (Campaign.state == "draft", "draft"),
        (and_(Campaign.state == "cancelled", collected == proven), "cancelled"),
        (and_(Campaign.state == "published", Campaign.ends_on >= now), "collecting"),
        (all_proven, "complete"),
        (Campaign.proof_deadline >= now, "awaiting_proof"),
        else_="overdue",
    )
    return select(
        Campaign,
        collected.label("collected"),
        confirmed.label("confirmed"),
        spent.label("spent"),
        proven.label("proven"),
        status.label("status"),
    ), status


def with_totals(row):
    """Attach the computed values to the campaign so the schema can show them."""
    campaign = row.Campaign
    campaign.status = row.status
    campaign.totals = {
        "collected_millimes": int(row.collected),
        "confirmed_millimes": int(row.confirmed),
        "spent_millimes": int(row.spent),
        "proven_millimes": int(row.proven),
        "missing_proof_millimes": int(row.collected - row.proven),
    }
    return campaign


def get_campaign(code, lock=False):
    """Find a campaign, or answer 404. `lock` makes two writers take turns."""
    if lock:
        db.session.execute(select(Campaign.id).where(Campaign.code == code).with_for_update())
    query, _ = campaign_query()
    row = db.session.execute(query.where(Campaign.code == code)).first()
    if row is None:
        abort(404, message="Campaign not found.")
    return with_totals(row)


def is_member(campaign, user):
    """The organiser and the partner association work on a campaign together."""
    return user is not None and user.id in (campaign.owner_id, campaign.association_id)


def get_visible_campaign(code):
    """A draft is only visible to its members."""
    campaign = get_campaign(code)
    if campaign.state == "draft" and not is_member(campaign, optional_user()):
        abort(404, message="Campaign not found.")
    return campaign


def get_owned_campaign(code):
    campaign = get_campaign(code, lock=True)
    if campaign.owner_id != current_user().id:
        abort(404 if campaign.state == "draft" else 403, message="This campaign is not yours.")
    return campaign


def get_member_campaign(code):
    campaign = get_campaign(code, lock=True)
    if not is_member(campaign, current_user()):
        abort(404 if campaign.state == "draft" else 403, message="You do not work on this campaign.")
    return campaign


def require_published(campaign):
    if campaign.state == "draft":
        abort(409, message="Publish the campaign first.")


def new_code():
    """A short public code without letters that look alike (0/O, 1/I)."""
    return "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))


# --- History ------------------------------------------------------------------


def entry_hash(entry):
    text = "|".join(
        [
            entry.prev_hash,
            str(entry.campaign_id),
            str(entry.seq),
            entry.at.isoformat(),
            entry.actor_role,
            entry.action,
            entry.details,
        ]
    )
    return hashlib.sha256(text.encode()).hexdigest()


def log(campaign, action, *, role=None, at=None, **details):
    """Add a line to the campaign's public history.

    Each line contains the hash of the line before it. Changing an old line
    would break every hash that follows. `role` and `at` are only given by the
    demo data, which has no logged-in caller.
    """
    last = db.session.scalar(
        select(HistoryEntry)
        .where(HistoryEntry.campaign_id == campaign.id)
        .order_by(HistoryEntry.seq.desc())
        .limit(1)
    )
    entry = HistoryEntry(
        campaign_id=campaign.id,
        seq=last.seq + 1 if last else 1,
        at=at or utcnow(),
        actor_role=role or current_role(),
        action=action,
        details=json.dumps(details, sort_keys=True, default=str, ensure_ascii=False),
        prev_hash=last.hash if last else FIRST_HASH,
    )
    entry.hash = entry_hash(entry)
    db.session.add(entry)


def read_history(campaign):
    entries = db.session.scalars(
        select(HistoryEntry).where(HistoryEntry.campaign_id == campaign.id).order_by(HistoryEntry.seq)
    ).all()
    previous, intact = FIRST_HASH, True
    for number, entry in enumerate(entries, start=1):
        if entry.seq != number or entry.prev_hash != previous or entry.hash != entry_hash(entry):
            intact = False
        previous = entry.hash
        entry.details_object = json.loads(entry.details)
    return entries, intact


# --- Automatic comparison -----------------------------------------------------


def compare(check):
    """Compare what the agent read with what the organiser declared.

    The agent only reads. These rules are plain code, so the same reading always
    gives the same flags, and text hidden in a receipt cannot change them.
    """
    receipt = check.receipt
    expense = receipt.expense
    campaign = expense.campaign
    flags = []

    def flag(code, message):
        flags.append({"code": code, "message": message})

    if check.read_amount_millimes is not None and check.read_amount_millimes != expense.amount_millimes:
        flag(
            "amount_differs",
            f"The receipt shows {tnd(check.read_amount_millimes)}, "
            f"the declared expense is {tnd(expense.amount_millimes)}.",
        )
    if check.read_date is not None:
        if check.read_date != expense.spent_on:
            flag("date_differs", f"The receipt is dated {check.read_date}, the expense {expense.spent_on}.")
        if check.read_date < campaign.starts_on:
            flag("before_campaign", f"The receipt is older than the campaign, which began on {campaign.starts_on}.")
    if check.read_vendor and not same_vendor(check.read_vendor, expense.vendor):
        flag("vendor_differs", f"The receipt names {check.read_vendor}, the expense names {expense.vendor}.")

    others = select(Receipt).join(Expense).where(
        Receipt.id != receipt.id, Receipt.state != "rejected", Expense.voided_at.is_(None)
    )
    if db.session.scalar(others.where(Receipt.original_sha256 == receipt.original_sha256).limit(1)):
        flag("same_file", "The same file is already attached to another expense.")
    elif check.read_number:
        same_number = db.session.scalars(
            others.join(Check).where(Check.read_number == check.read_number)
        ).all()
        if any(same_vendor(check.read_vendor or "", other.check.read_vendor or "") for other in same_number):
            flag("same_number", f"Receipt number {check.read_number} from this vendor was already used.")

    if (
        campaign.association_id
        and expense.payment_method == "cash"
        and expense.amount_millimes > CASH_LIMIT_MILLIMES
    ):
        flag("large_cash", "Cash payment above 500 TND on a campaign run with an association.")

    if check.read_amount_millimes is None:
        return "unreadable", flags
    return ("attention" if flags else "match"), flags


def same_vendor(first, second):
    def words(name):
        return {w for w in "".join(c if c.isalnum() else " " for c in name.casefold()).split() if len(w) > 2}

    a, b = words(first), words(second)
    return bool(a and b) and (a <= b or b <= a)


def tnd(millimes):
    return f"{millimes / 1000:,.3f} TND"
