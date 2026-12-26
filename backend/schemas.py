"""What each request must contain and what each response shows."""

from datetime import UTC

from flask_smorest.fields import Upload
from marshmallow import Schema, ValidationError, fields, validate, validates_schema

from . import models as m


def text(limit, required=True, **kwargs):
    rules = [validate.Length(max=limit)]
    if required:
        rules.append(validate.Regexp(r"(?s).*\S", error="This cannot be empty."))
    else:
        kwargs.setdefault("allow_none", True)
    return fields.String(required=required, validate=rules, **kwargs)


def one_of(values, **kwargs):
    return fields.String(validate=validate.OneOf(values), **kwargs)


class UtcDateTime(fields.DateTime):
    """The database stores UTC without an offset; the API writes the offset."""

    def _serialize(self, value, attr, obj, **kwargs):
        aware = value.replace(tzinfo=UTC) if value else None
        return super()._serialize(aware, attr, obj, **kwargs)


MAX_MILLIMES = 10**12  # one billion dinars, to catch typing errors


def money(minimum=1, **kwargs):
    return fields.Integer(
        strict=True,
        validate=validate.Range(min=minimum, max=MAX_MILLIMES),
        metadata={"description": "Integer amount in millimes. 1 TND = 1000 millimes.", "example": 250000},
        **kwargs,
    )


# --- Accounts -----------------------------------------------------------------


class RegisterSchema(Schema):
    email = fields.Email(required=True, validate=validate.Length(max=254))
    password = fields.String(required=True, load_only=True, validate=validate.Length(min=10, max=128))
    display_name = text(120)
    role = one_of(("influencer", "association"), required=True)
    public_profile_url = fields.URL(schemes={"https"}, allow_none=True, validate=validate.Length(max=300))


class UserSchema(Schema):
    id = fields.Integer()
    email = fields.Email()
    display_name = fields.String()
    role = one_of(m.ROLES)
    public_profile_url = fields.String()
    approved = fields.Boolean()


class PublicUserSchema(Schema):
    id = fields.Integer()
    display_name = fields.String()
    public_profile_url = fields.String()
    approved = fields.Boolean()


class UserQuerySchema(Schema):
    approved = fields.Boolean()


class TokenRequestSchema(Schema):
    grant_type = one_of(("password", "refresh_token", "client_credentials"), required=True)
    username = fields.String(metadata={"description": "Email, for the password grant."})
    password = fields.String()
    refresh_token = fields.String()
    client_id = fields.String()
    client_secret = fields.String()
    scope = fields.String()


class TokenSchema(Schema):
    access_token = fields.String()
    token_type = fields.String()
    expires_in = fields.Integer()
    refresh_token = fields.String()


# --- Beneficiaries ------------------------------------------------------------


class BeneficiarySchema(Schema):
    id = fields.Integer(dump_only=True)
    kind = one_of(m.BENEFICIARY_KINDS, required=True)
    public_label = text(
        160,
        metadata={"description": "Shown publicly. For a person, use a neutral label, never a name or an illness."},
    )
    consent_reference = text(
        200,
        required=False,
        metadata={"description": "Private. Where the written consent is kept. Required for a person."},
    )

    @validates_schema
    def person_needs_consent(self, data, **_):
        if data.get("kind") == "person" and not (data.get("consent_reference") or "").strip():
            raise ValidationError(
                "Say where the written consent is kept before registering a person.", "consent_reference"
            )


class PublicBeneficiarySchema(Schema):
    kind = fields.String()
    public_label = fields.String()


# --- Campaigns ----------------------------------------------------------------


class TotalsSchema(Schema):
    collected_millimes = fields.Integer()
    confirmed_millimes = fields.Integer()
    spent_millimes = fields.Integer()
    proven_millimes = fields.Integer()
    missing_proof_millimes = fields.Integer()


STATUSES = ("draft", "collecting", "awaiting_proof", "overdue", "complete", "cancelled")


class CampaignInputSchema(Schema):
    beneficiary_id = fields.Integer(required=True)
    association_id = fields.Integer(allow_none=True, load_default=None)
    title = text(140)
    description = text(4000, required=False, load_default="")
    donation_channel = text(200, metadata={"description": "Where people give. Amana never receives the money."})
    goal_millimes = money(required=True)
    starts_on = fields.Date(required=True)
    ends_on = fields.Date(required=True)
    proof_deadline = fields.Date(required=True)
    authorisation_status = one_of(m.AUTHORISATION, load_default="not_provided")
    authorisation_reference = text(120, required=False, load_default=None)
    authorisation_body = text(160, required=False, load_default=None)
    authorisation_valid_until = fields.Date(allow_none=True, load_default=None)

    @validates_schema
    def check_together(self, data, **_):
        if data["ends_on"] < data["starts_on"]:
            raise ValidationError("The end date is before the start date.", "ends_on")
        if data["proof_deadline"] <= data["ends_on"]:
            raise ValidationError("The proof deadline must come after the end date.", "proof_deadline")
        if data["authorisation_status"] != "not_provided" and not data["authorisation_reference"]:
            raise ValidationError("Give the permit or platform reference.", "authorisation_reference")


class CampaignSchema(Schema):
    code = fields.String()
    title = fields.String()
    description = fields.String()
    donation_channel = fields.String()
    goal_millimes = fields.Integer()
    starts_on = fields.Date()
    ends_on = fields.Date()
    proof_deadline = fields.Date()
    authorisation_status = fields.String()
    authorisation_reference = fields.String()
    authorisation_body = fields.String()
    authorisation_valid_until = fields.Date()
    status = one_of(STATUSES)
    cancel_reason = fields.String()
    published_at = UtcDateTime()
    totals = fields.Nested(TotalsSchema)
    organiser = fields.Nested(PublicUserSchema, attribute="owner")
    association = fields.Nested(PublicUserSchema)
    beneficiary = fields.Nested(PublicBeneficiarySchema)
    beneficiary_id = fields.Integer()


class CampaignQuerySchema(Schema):
    q = fields.String(validate=validate.Length(max=100), metadata={"description": "Search in titles and names."})
    status = one_of(STATUSES[1:])
    mine = fields.Boolean(
        load_default=False, metadata={"description": "Only campaigns you work on, drafts included. Needs a token."}
    )
    page = fields.Integer(load_default=1, validate=validate.Range(min=1, max=100000))
    page_size = fields.Integer(load_default=20, validate=validate.Range(min=1, max=100))


class CampaignPageSchema(Schema):
    items = fields.List(fields.Nested(CampaignSchema))
    total = fields.Integer()
    page = fields.Integer()
    page_size = fields.Integer()


class ReasonSchema(Schema):
    reason = text(400)


class HistoryEntrySchema(Schema):
    seq = fields.Integer()
    at = UtcDateTime()
    actor_role = fields.String()
    action = fields.String()
    details = fields.Dict(attribute="details_object")
    prev_hash = fields.String()
    hash = fields.String()


class HistorySchema(Schema):
    intact = fields.Boolean(metadata={"description": "True when every hash still matches the line before it."})
    entries = fields.List(fields.Nested(HistoryEntrySchema))


class StatsSchema(Schema):
    campaigns = fields.Integer()
    collected_millimes = fields.Integer()
    proven_millimes = fields.Integer()
    by_status = fields.Dict(keys=fields.String(), values=fields.Integer())


# --- Money --------------------------------------------------------------------


class CollectionSchema(Schema):
    id = fields.Integer(dump_only=True)
    amount_millimes = money(minimum=0, required=True)
    collected_on = fields.Date(required=True)
    channel = one_of(m.CHANNELS, required=True)
    note = text(300, required=False)
    confirmed_at = UtcDateTime(dump_only=True)
    voided_at = UtcDateTime(dump_only=True)


class FlagSchema(Schema):
    code = fields.String()
    message = fields.String()


class CheckSchema(Schema):
    id = fields.Integer()
    receipt_id = fields.Integer()
    state = fields.String()
    result = fields.String()
    read_amount_millimes = fields.Integer()
    read_date = fields.Date()
    read_vendor = fields.String()
    read_number = fields.String()
    agent_note = fields.String()
    engine = fields.String()
    flags = fields.List(fields.Nested(FlagSchema))
    created_at = UtcDateTime()
    finished_at = UtcDateTime()


class ReceiptSchema(Schema):
    """For the people who work on the campaign, the verifier and the agent."""

    id = fields.Integer()
    expense_id = fields.Integer()
    state = fields.String()
    review_note = fields.String()
    organiser_reply = fields.String()
    reviewed_at = UtcDateTime()
    created_at = UtcDateTime()
    file_type = fields.String(attribute="original_type")
    has_public_copy = fields.Function(lambda receipt: receipt.public_type is not None)
    check = fields.Nested(CheckSchema)


class PublicReceiptSchema(Schema):
    """Flags are left out: only a person's decision is published."""

    id = fields.Integer()
    state = fields.String()
    review_note = fields.String()
    organiser_reply = fields.String()
    has_public_copy = fields.Function(lambda receipt: receipt.public_type is not None)


class ExpenseSchema(Schema):
    id = fields.Integer(dump_only=True)
    amount_millimes = money(required=True)
    spent_on = fields.Date(required=True)
    vendor = text(160)
    description = text(300)
    category = one_of(m.EXPENSE_CATEGORIES, required=True)
    payment_method = one_of(m.CHANNELS, required=True)
    voided_at = UtcDateTime(dump_only=True)
    receipts = fields.List(fields.Nested(PublicReceiptSchema), dump_only=True)


class ExpenseSummarySchema(ExpenseSchema):
    class Meta:
        exclude = ("receipts",)


class CampaignSummarySchema(Schema):
    code = fields.String()
    title = fields.String()
    starts_on = fields.Date()
    ends_on = fields.Date()
    organiser = fields.Nested(PublicUserSchema, attribute="owner")


class ReviewItemSchema(ReceiptSchema):
    expense = fields.Nested(ExpenseSummarySchema)
    campaign = fields.Nested(CampaignSummarySchema, attribute="expense.campaign")


class ReceiptQuerySchema(Schema):
    state = one_of(m.RECEIPT_STATES)


class UploadSchema(Schema):
    file = Upload(required=True, metadata={"description": "The receipt: PDF, PNG or JPEG, 2 MB at most. Private."})
    public_file = Upload(metadata={"description": "Optional copy with personal details hidden. Public."})


class ReviewSchema(Schema):
    decision = one_of(("accepted", "rejected"), required=True)
    note = text(400, required=False, load_default=None)

    @validates_schema
    def rejection_needs_a_reason(self, data, **_):
        if data["decision"] == "rejected" and not (data["note"] or "").strip():
            raise ValidationError("Explain why the receipt is rejected.", "note")


class ReplySchema(Schema):
    reply = text(400)


class CheckQuerySchema(Schema):
    state = one_of(m.CHECK_STATES, load_default="queued")


class CheckJobSchema(Schema):
    id = fields.Integer()
    receipt_id = fields.Integer()
    state = fields.String()
    file_type = fields.String(attribute="receipt.original_type")
    created_at = UtcDateTime()


class ReadingSchema(Schema):
    """What the agent read. Leave a field out, or null, when it is not legible."""

    amount_millimes = money(minimum=0, allow_none=True, load_default=None)
    date = fields.Date(allow_none=True, load_default=None)
    vendor = text(160, required=False, load_default=None)
    number = text(60, required=False, load_default=None)
    note = text(500, required=False, load_default=None)
    engine = text(60)
