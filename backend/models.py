"""The database: eight tables. docs/database.md explains why each one exists."""

from datetime import UTC, datetime

from sqlalchemy import DDL, CheckConstraint, Index, UniqueConstraint, event
from sqlalchemy.engine import Engine

from .extensions import db

ROLES = ("influencer", "association", "verifier")
BENEFICIARY_KINDS = ("association", "hospital", "school", "person", "other")
CAMPAIGN_STATES = ("draft", "published", "cancelled")
AUTHORISATION = ("not_provided", "authorised", "licensed_platform")
CHANNELS = ("bank_transfer", "postal_transfer", "cheque", "cash", "mobile_payment", "platform")
EXPENSE_CATEGORIES = ("goods", "medical", "transport", "fees", "transfer_to_cause", "refund", "other")
RECEIPT_STATES = ("pending", "accepted", "rejected")
CHECK_STATES = ("queued", "done")
CHECK_RESULTS = ("match", "attention", "unreadable")


def utcnow():
    return datetime.now(UTC).replace(tzinfo=None)


def choice(values, name):
    """Text column limited to a list of values by a CHECK constraint."""
    return db.Enum(*values, name=name, native_enum=False, create_constraint=True, length=24)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    display_name = db.Column(db.String(120), nullable=False)
    role = db.Column(choice(ROLES, "user_role"), nullable=False)
    public_profile_url = db.Column(db.String(300))
    approved_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    @property
    def approved(self):
        return self.approved_at is not None


class Beneficiary(db.Model):
    __tablename__ = "beneficiaries"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.ForeignKey("users.id"), nullable=False, index=True)
    kind = db.Column(choice(BENEFICIARY_KINDS, "beneficiary_kind"), nullable=False)
    public_label = db.Column(db.String(160), nullable=False)
    # Private: where the written consent is kept. Never returned publicly.
    consent_reference = db.Column(db.String(200))

    owner = db.relationship("User")


class Campaign(db.Model):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint("goal_millimes > 0", name="goal_positive"),
        CheckConstraint("ends_on >= starts_on", name="ends_after_start"),
        CheckConstraint("proof_deadline > ends_on", name="proof_after_end"),
        Index("ix_campaigns_state_deadline", "state", "proof_deadline"),
    )

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(12), nullable=False, unique=True)
    owner_id = db.Column(db.ForeignKey("users.id"), nullable=False, index=True)
    association_id = db.Column(db.ForeignKey("users.id"), index=True)
    beneficiary_id = db.Column(db.ForeignKey("beneficiaries.id"), nullable=False, index=True)
    title = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    donation_channel = db.Column(db.String(200), nullable=False)
    goal_millimes = db.Column(db.BigInteger, nullable=False)
    starts_on = db.Column(db.Date, nullable=False)
    ends_on = db.Column(db.Date, nullable=False)
    proof_deadline = db.Column(db.Date, nullable=False)
    authorisation_status = db.Column(
        choice(AUTHORISATION, "authorisation_status"), nullable=False, default="not_provided"
    )
    authorisation_reference = db.Column(db.String(120))
    authorisation_body = db.Column(db.String(160))
    authorisation_valid_until = db.Column(db.Date)
    state = db.Column(choice(CAMPAIGN_STATES, "campaign_state"), nullable=False, default="draft")
    cancel_reason = db.Column(db.String(400))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    published_at = db.Column(db.DateTime)

    owner = db.relationship("User", foreign_keys=[owner_id])
    association = db.relationship("User", foreign_keys=[association_id])
    beneficiary = db.relationship("Beneficiary")


class Collection(db.Model):
    """Money the influencer says was collected."""

    __tablename__ = "collections"
    # Zero is allowed: it is how an organiser states that nothing came in.
    __table_args__ = (CheckConstraint("amount_millimes >= 0", name="collected_not_negative"),)

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.ForeignKey("campaigns.id"), nullable=False, index=True)
    amount_millimes = db.Column(db.BigInteger, nullable=False)
    collected_on = db.Column(db.Date, nullable=False)
    channel = db.Column(choice(CHANNELS, "collection_channel"), nullable=False)
    note = db.Column(db.String(300))
    confirmed_at = db.Column(db.DateTime)
    confirmed_by_id = db.Column(db.ForeignKey("users.id"))
    voided_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    campaign = db.relationship("Campaign")


class Expense(db.Model):
    """Money the organiser says was spent."""

    __tablename__ = "expenses"
    __table_args__ = (CheckConstraint("amount_millimes > 0", name="spent_positive"),)

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.ForeignKey("campaigns.id"), nullable=False, index=True)
    created_by_id = db.Column(db.ForeignKey("users.id"), nullable=False)
    amount_millimes = db.Column(db.BigInteger, nullable=False)
    spent_on = db.Column(db.Date, nullable=False)
    vendor = db.Column(db.String(160), nullable=False)
    description = db.Column(db.String(300), nullable=False)
    category = db.Column(choice(EXPENSE_CATEGORIES, "expense_category"), nullable=False)
    payment_method = db.Column(choice(CHANNELS, "payment_method"), nullable=False)
    voided_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    campaign = db.relationship("Campaign")
    created_by = db.relationship("User")
    receipts = db.relationship("Receipt", back_populates="expense", order_by="Receipt.id")


class Receipt(db.Model):
    __tablename__ = "receipts"

    id = db.Column(db.Integer, primary_key=True)
    expense_id = db.Column(db.ForeignKey("expenses.id"), nullable=False, index=True)
    # The file itself. "deferred" means it is only loaded when it is asked for,
    # so listing receipts stays fast.
    original_content = db.deferred(db.Column(db.LargeBinary, nullable=False))
    original_type = db.Column(db.String(40), nullable=False)
    original_sha256 = db.Column(db.String(64), nullable=False, index=True)
    # Optional copy with personal details hidden. This is the only one shown publicly.
    public_content = db.deferred(db.Column(db.LargeBinary))
    public_type = db.Column(db.String(40))
    state = db.Column(choice(RECEIPT_STATES, "receipt_state"), nullable=False, default="pending", index=True)
    reviewed_by_id = db.Column(db.ForeignKey("users.id"))
    reviewed_at = db.Column(db.DateTime)
    review_note = db.Column(db.String(400))
    organiser_reply = db.Column(db.String(400))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    expense = db.relationship("Expense", back_populates="receipts")
    check = db.relationship("Check", back_populates="receipt", uselist=False)


class Check(db.Model):
    """One job for the agent, and what it read on the receipt."""

    __tablename__ = "checks"

    id = db.Column(db.Integer, primary_key=True)
    receipt_id = db.Column(db.ForeignKey("receipts.id"), nullable=False, unique=True)
    state = db.Column(choice(CHECK_STATES, "check_state"), nullable=False, default="queued", index=True)
    result = db.Column(choice(CHECK_RESULTS, "check_result"))
    read_amount_millimes = db.Column(db.BigInteger)
    read_date = db.Column(db.Date)
    read_vendor = db.Column(db.String(160))
    read_number = db.Column(db.String(60), index=True)
    agent_note = db.Column(db.String(500))
    engine = db.Column(db.String(60))
    flags = db.Column(db.JSON, nullable=False, default=list)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    finished_at = db.Column(db.DateTime)

    receipt = db.relationship("Receipt", back_populates="check")


class HistoryEntry(db.Model):
    """Public log of a campaign. Rows are only ever added."""

    __tablename__ = "history"
    __table_args__ = (UniqueConstraint("campaign_id", "seq", name="one_seq_per_campaign"),)

    id = db.Column(db.Integer, primary_key=True)
    campaign_id = db.Column(db.ForeignKey("campaigns.id"), nullable=False)
    seq = db.Column(db.Integer, nullable=False)
    at = db.Column(db.DateTime, nullable=False)
    actor_role = db.Column(db.String(24), nullable=False)
    action = db.Column(db.String(40), nullable=False)
    details = db.Column(db.Text, nullable=False)
    prev_hash = db.Column(db.String(64), nullable=False)
    hash = db.Column(db.String(64), nullable=False)


# The database itself refuses to change or delete a history row, so a bug in
# the Python code cannot do it either.
for operation in ("UPDATE", "DELETE"):
    event.listen(
        HistoryEntry.__table__,
        "after_create",
        DDL(
            f"CREATE TRIGGER history_no_{operation.lower()} BEFORE {operation} ON history "
            "BEGIN SELECT RAISE(ABORT, 'history is append-only'); END"
        ).execute_if(dialect="sqlite"),
    )
event.listen(
    HistoryEntry.__table__,
    "after_create",
    DDL(
        "CREATE OR REPLACE FUNCTION refuse_history_change() RETURNS trigger AS $$ "
        "BEGIN RAISE EXCEPTION 'history is append-only'; END; $$ LANGUAGE plpgsql"
    ).execute_if(dialect="postgresql"),
)
event.listen(
    HistoryEntry.__table__,
    "after_create",
    DDL(
        "CREATE TRIGGER history_append_only BEFORE UPDATE OR DELETE ON history "
        "FOR EACH ROW EXECUTE FUNCTION refuse_history_change()"
    ).execute_if(dialect="postgresql"),
)


@event.listens_for(Engine, "connect")
def enable_sqlite_foreign_keys(connection, _record):
    """SQLite ignores foreign keys unless each connection asks for them."""
    if type(connection).__module__.startswith("sqlite3"):
        connection.execute("PRAGMA foreign_keys=ON")
