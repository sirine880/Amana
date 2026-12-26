"""Who the money is for. A complete CRUD on one table."""

from flask_smorest import Blueprint, abort
from sqlalchemy import select

from ..extensions import db
from ..models import Beneficiary, Campaign
from ..schemas import BeneficiarySchema
from ..services import current_user, login_required
from .users import TOKEN_NEEDED

blp = Blueprint("beneficiaries", __name__, description="Who the money is for (private to the organiser)")


def get_mine(beneficiary_id):
    beneficiary = db.session.get(Beneficiary, beneficiary_id)
    if beneficiary is None or beneficiary.owner_id != current_user().id:
        abort(404, message="Beneficiary not found.")
    return beneficiary


def refuse_if_public(beneficiary):
    """A promise made in public must not quietly change its beneficiary."""
    used = select(Campaign.id).where(Campaign.beneficiary_id == beneficiary.id, Campaign.state != "draft")
    if db.session.scalar(used.limit(1)):
        abort(409, message="A published campaign names this beneficiary, so it can no longer change.")


@blp.post("/beneficiaries")
@login_required("influencer")
@blp.arguments(BeneficiarySchema)
@blp.response(201, BeneficiarySchema)
@blp.doc(security=TOKEN_NEEDED)
def create(data):
    """Create a beneficiary"""
    beneficiary = Beneficiary(owner_id=current_user().id, **data)
    db.session.add(beneficiary)
    db.session.commit()
    return beneficiary


@blp.get("/beneficiaries")
@login_required("influencer")
@blp.response(200, BeneficiarySchema(many=True))
@blp.doc(security=TOKEN_NEEDED)
def list_mine():
    """List my beneficiaries"""
    return db.session.scalars(
        select(Beneficiary).where(Beneficiary.owner_id == current_user().id).order_by(Beneficiary.id)
    ).all()


@blp.get("/beneficiaries/<int:beneficiary_id>")
@login_required("influencer")
@blp.response(200, BeneficiarySchema)
@blp.doc(security=TOKEN_NEEDED)
def read(beneficiary_id):
    """Show one of my beneficiaries"""
    return get_mine(beneficiary_id)


@blp.put("/beneficiaries/<int:beneficiary_id>")
@login_required("influencer")
@blp.arguments(BeneficiarySchema)
@blp.response(200, BeneficiarySchema)
@blp.doc(security=TOKEN_NEEDED)
def update(data, beneficiary_id):
    """Replace a beneficiary, while no published campaign names it"""
    beneficiary = get_mine(beneficiary_id)
    refuse_if_public(beneficiary)
    beneficiary.kind = data["kind"]
    beneficiary.public_label = data["public_label"]
    beneficiary.consent_reference = data.get("consent_reference")
    db.session.commit()
    return beneficiary


@blp.delete("/beneficiaries/<int:beneficiary_id>")
@login_required("influencer")
@blp.response(204)
@blp.doc(security=TOKEN_NEEDED)
def delete(beneficiary_id):
    """Delete a beneficiary that no campaign uses"""
    beneficiary = get_mine(beneficiary_id)
    if db.session.scalar(select(Campaign.id).where(Campaign.beneficiary_id == beneficiary.id).limit(1)):
        abort(409, message="A campaign uses this beneficiary.")
    db.session.delete(beneficiary)
    db.session.commit()
