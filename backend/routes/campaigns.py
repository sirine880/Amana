"""Campaigns: the promise made in public."""

import io

import segno
from flask import Response, current_app, request
from flask_smorest import Blueprint, abort
from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from ..extensions import db
from ..models import Beneficiary, Campaign, User, utcnow
from ..schemas import (
    CampaignInputSchema,
    CampaignPageSchema,
    CampaignQuerySchema,
    CampaignSchema,
    HistorySchema,
    ReasonSchema,
    StatsSchema,
)
from ..services import (
    campaign_query,
    current_user,
    get_campaign,
    get_owned_campaign,
    get_visible_campaign,
    log,
    login_required,
    new_code,
    optional_user,
    read_history,
    today,
    with_totals,
)
from .users import TOKEN_NEEDED

blp = Blueprint("campaigns", __name__, description="Register an appeal and follow it")

# After publication only these may change, and the history shows old and new values.
EDITABLE_AFTER_PUBLICATION = {
    "title",
    "description",
    "authorisation_status",
    "authorisation_reference",
    "authorisation_body",
    "authorisation_valid_until",
}


def check_links(data):
    """The beneficiary must be mine and the partner must be an approved association."""
    beneficiary = db.session.get(Beneficiary, data["beneficiary_id"])
    if beneficiary is None or beneficiary.owner_id != current_user().id:
        abort(422, message="Choose one of your beneficiaries.")
    if data["association_id"] is not None:
        partner = db.session.get(User, data["association_id"])
        if partner is None or partner.role != "association" or not partner.approved:
            abort(422, message="The partner must be an approved association.")


@blp.post("/campaigns")
@login_required("influencer")
@blp.arguments(CampaignInputSchema)
@blp.response(201, CampaignSchema)
@blp.doc(security=TOKEN_NEEDED)
def create(data):
    """Create a campaign, as a private draft"""
    check_links(data)
    campaign = Campaign(owner_id=current_user().id, code=new_code(), **data)
    db.session.add(campaign)
    db.session.commit()
    return get_campaign(campaign.code)


@blp.get("/campaigns")
@blp.arguments(CampaignQuerySchema, location="query")
@blp.response(200, CampaignPageSchema)
def list_campaigns(filters):
    """Search the public register"""
    query, status = campaign_query()
    owner = aliased(User)
    query = query.join(owner, owner.id == Campaign.owner_id)
    if filters["mine"]:
        user = optional_user() or abort(401, message="Log in to see your campaigns.")
        query = query.where(or_(Campaign.owner_id == user.id, Campaign.association_id == user.id))
    else:
        query = query.where(Campaign.state != "draft")
    if "q" in filters:
        query = query.where(
            or_(
                Campaign.title.icontains(filters["q"], autoescape=True),
                owner.display_name.icontains(filters["q"], autoescape=True),
                Campaign.code == filters["q"].strip().upper(),
            )
        )
    if "status" in filters:
        query = query.where(status == filters["status"])

    total = db.session.scalar(select(func.count()).select_from(query.subquery()))
    page, size = filters["page"], filters["page_size"]
    rows = db.session.execute(query.order_by(Campaign.id.desc()).limit(size).offset((page - 1) * size)).all()
    return {"items": [with_totals(row) for row in rows], "total": total, "page": page, "page_size": size}


@blp.get("/campaigns/<string:code>")
@blp.response(200, CampaignSchema)
def read(code):
    """Show a campaign with its totals and status"""
    return get_visible_campaign(code)


@blp.put("/campaigns/<string:code>")
@login_required("influencer")
@blp.arguments(CampaignInputSchema)
@blp.response(200, CampaignSchema)
@blp.alt_response(409, description="The field is locked after publication")
@blp.doc(security=TOKEN_NEEDED)
def update(data, code):
    """Replace a campaign

    A draft can change freely. After publication the goal, beneficiary, partner,
    dates and donation channel are locked, and other changes appear in the history.
    """
    campaign = get_owned_campaign(code)
    changes = {name: value for name, value in data.items() if getattr(campaign, name) != value}
    if campaign.state == "draft":
        check_links(data)
    else:
        locked = sorted(set(changes) - EDITABLE_AFTER_PUBLICATION)
        if locked:
            abort(409, message=f"Locked after publication: {', '.join(locked)}.")
        if changes:
            log(
                campaign,
                "campaign_changed",
                before={name: getattr(campaign, name) for name in changes},
                after=changes,
            )
    for name, value in changes.items():
        setattr(campaign, name, value)
    db.session.commit()
    return get_campaign(code)


@blp.delete("/campaigns/<string:code>")
@login_required("influencer")
@blp.response(204)
@blp.alt_response(409, description="A published campaign cannot be deleted")
@blp.doc(security=TOKEN_NEEDED)
def delete(code):
    """Delete a draft"""
    campaign = get_owned_campaign(code)
    if campaign.state != "draft":
        abort(409, message="A published campaign cannot be deleted. Cancel it instead.")
    db.session.delete(campaign)
    db.session.commit()


@blp.put("/campaigns/<string:code>/publication")
@login_required("influencer")
@blp.response(200, CampaignSchema)
@blp.doc(security=TOKEN_NEEDED)
def publish(code):
    """Publish a draft. It cannot be hidden again"""
    campaign = get_owned_campaign(code)
    if not current_user().approved:
        abort(403, message="A verifier must approve your account before you can publish.")
    if campaign.state == "cancelled":
        abort(409, message="This campaign was cancelled.")
    if campaign.state == "draft":
        if campaign.ends_on < today():
            abort(409, message="The end date has already passed. Change the dates first.")
        campaign.state = "published"
        campaign.published_at = utcnow()
        log(
            campaign,
            "campaign_published",
            title=campaign.title,
            goal_millimes=campaign.goal_millimes,
            beneficiary=campaign.beneficiary.public_label,
            donation_channel=campaign.donation_channel,
            ends_on=campaign.ends_on,
            proof_deadline=campaign.proof_deadline,
        )
        db.session.commit()
    return get_campaign(code)


@blp.put("/campaigns/<string:code>/cancellation")
@login_required("influencer")
@blp.arguments(ReasonSchema)
@blp.response(200, CampaignSchema)
@blp.doc(security=TOKEN_NEEDED)
def cancel(data, code):
    """Cancel a published campaign

    Money already collected still has to be accounted for: spent, refunded or
    passed to another cause.
    """
    campaign = get_owned_campaign(code)
    if campaign.state == "draft":
        abort(409, message="A draft can simply be deleted.")
    if campaign.state == "published":
        campaign.state = "cancelled"
        campaign.cancel_reason = data["reason"]
        log(campaign, "campaign_cancelled", reason=data["reason"])
        db.session.commit()
    return get_campaign(code)


@blp.get("/campaigns/<string:code>/history")
@blp.response(200, HistorySchema)
def history(code):
    """Show every public event of a campaign, and whether the log is intact"""
    entries, intact = read_history(get_visible_campaign(code))
    return {"entries": entries, "intact": intact}


@blp.get("/campaigns/<string:code>/qr")
@blp.response(200, content_type="image/svg+xml", description="A QR code that opens the campaign page")
def qr_code(code):
    """Get the QR code to put in a story or bio"""
    campaign = get_visible_campaign(code)
    base = current_app.config["PUBLIC_URL"] or request.host_url.rstrip("/")
    image = io.BytesIO()
    segno.make(f"{base}/c/{campaign.code}", error="m").save(image, kind="svg", scale=8, border=4, light="#fff")
    return Response(image.getvalue(), mimetype="image/svg+xml")


@blp.get("/stats")
@blp.response(200, StatsSchema)
def stats():
    """Totals over the whole public register"""
    query, _ = campaign_query()
    table = query.where(Campaign.state != "draft").subquery()
    rows = db.session.execute(
        select(
            table.c.status,
            func.count(),
            func.coalesce(func.sum(table.c.collected), 0),
            func.coalesce(func.sum(table.c.proven), 0),
        ).group_by(table.c.status)
    ).all()
    return {
        "campaigns": sum(row[1] for row in rows),
        "collected_millimes": int(sum(row[2] for row in rows)),
        "proven_millimes": int(sum(row[3] for row in rows)),
        "by_status": {row[0]: row[1] for row in rows},
    }
