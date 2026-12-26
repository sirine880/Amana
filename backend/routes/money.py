"""Money declared as collected, and money declared as spent."""

from flask_smorest import Blueprint, abort
from sqlalchemy import select

from ..extensions import db
from ..models import Collection, Expense, utcnow
from ..schemas import CollectionSchema, ExpenseSchema
from ..services import (
    current_user,
    get_campaign,
    get_member_campaign,
    get_owned_campaign,
    get_visible_campaign,
    log,
    login_required,
    require_published,
    tnd,
    today,
)
from .users import TOKEN_NEEDED

blp = Blueprint("money", __name__, description="Declare money collected and money spent")


def refuse_future(day):
    if day > today():
        abort(422, message="The date is in the future.")


# --- Collected ----------------------------------------------------------------


@blp.get("/campaigns/<string:code>/collections")
@blp.response(200, CollectionSchema(many=True))
def list_collections(code):
    """List the money declared as collected, cancelled lines included"""
    campaign = get_visible_campaign(code)
    return db.session.scalars(
        select(Collection).where(Collection.campaign_id == campaign.id).order_by(Collection.id)
    ).all()


@blp.post("/campaigns/<string:code>/collections")
@login_required("influencer")
@blp.arguments(CollectionSchema)
@blp.response(201, CollectionSchema)
@blp.doc(security=TOKEN_NEEDED)
def declare_collection(data, code):
    """Declare money collected (zero is allowed: nothing came in)"""
    campaign = get_owned_campaign(code)
    require_published(campaign)
    refuse_future(data["collected_on"])
    if data["collected_on"] < campaign.starts_on:
        abort(422, message="The date is before the start of the campaign.")
    collection = Collection(campaign_id=campaign.id, **data)
    db.session.add(collection)
    db.session.flush()
    log(campaign, "collection_declared", collection=collection.id, amount_millimes=collection.amount_millimes)
    db.session.commit()
    return collection


def find_collection(collection_id):
    collection = db.session.get(Collection, collection_id) or abort(404, message="Collection not found.")
    get_campaign(collection.campaign.code, lock=True)
    db.session.refresh(collection)
    return collection


@blp.put("/collections/<int:collection_id>/confirmation")
@login_required("association")
@blp.response(200, CollectionSchema)
@blp.doc(security=TOKEN_NEEDED)
def confirm_collection(collection_id):
    """Confirm that the association received this money (association)"""
    collection = find_collection(collection_id)
    user = current_user()
    if collection.campaign.association_id != user.id:
        abort(403, message="Only the partner association of this campaign can confirm.")
    if not user.approved:
        abort(403, message="A verifier must approve your account first.")
    if collection.voided_at:
        abort(409, message="This line was cancelled.")
    if collection.confirmed_at is None:
        collection.confirmed_at = utcnow()
        collection.confirmed_by_id = user.id
        log(
            collection.campaign,
            "collection_confirmed",
            collection=collection.id,
            amount_millimes=collection.amount_millimes,
        )
        db.session.commit()
    return collection


@blp.delete("/collections/<int:collection_id>")
@login_required("influencer")
@blp.response(204)
@blp.doc(security=TOKEN_NEEDED)
def void_collection(collection_id):
    """Cancel a wrong line. It stays visible, crossed out"""
    collection = find_collection(collection_id)
    campaign = get_campaign(collection.campaign.code)
    if campaign.owner_id != current_user().id:
        abort(403, message="This campaign is not yours.")
    if collection.voided_at:
        return
    if collection.confirmed_at:
        abort(409, message="The association already confirmed this money.")
    if campaign.totals["collected_millimes"] - collection.amount_millimes < campaign.totals["spent_millimes"]:
        abort(409, message="More money would then be spent than collected. Cancel an expense first.")
    collection.voided_at = utcnow()
    log(campaign, "collection_cancelled", collection=collection.id, amount_millimes=collection.amount_millimes)
    db.session.commit()


# --- Spent --------------------------------------------------------------------


def refuse_overspending(campaign, amount, replaced=0):
    available = campaign.totals["collected_millimes"] - campaign.totals["spent_millimes"] + replaced
    if amount > available:
        abort(409, message=f"Only {tnd(available)} of the money collected is left to account for.")


def find_expense(expense_id):
    """An expense and its campaign, for someone who works on that campaign."""
    expense = db.session.get(Expense, expense_id) or abort(404, message="Expense not found.")
    campaign = get_member_campaign(expense.campaign.code)
    db.session.refresh(expense)
    return expense, campaign


def refuse_if_proven(expense):
    if any(receipt.state == "accepted" for receipt in expense.receipts):
        abort(409, message="A verifier accepted the receipt, so this expense can no longer change.")


@blp.get("/campaigns/<string:code>/expenses")
@blp.response(200, ExpenseSchema(many=True))
def list_expenses(code):
    """List the money declared as spent, with the state of each receipt"""
    campaign = get_visible_campaign(code)
    return db.session.scalars(select(Expense).where(Expense.campaign_id == campaign.id).order_by(Expense.id)).all()


@blp.post("/campaigns/<string:code>/expenses")
@login_required("influencer", "association")
@blp.arguments(ExpenseSchema)
@blp.response(201, ExpenseSchema)
@blp.doc(security=TOKEN_NEEDED)
def declare_expense(data, code):
    """Declare an expense"""
    campaign = get_member_campaign(code)
    require_published(campaign)
    refuse_future(data["spent_on"])
    refuse_overspending(campaign, data["amount_millimes"])
    expense = Expense(campaign_id=campaign.id, created_by_id=current_user().id, **data)
    db.session.add(expense)
    db.session.flush()
    log(
        campaign,
        "expense_declared",
        expense=expense.id,
        amount_millimes=expense.amount_millimes,
        vendor=expense.vendor,
    )
    db.session.commit()
    return expense


@blp.get("/expenses/<int:expense_id>")
@blp.response(200, ExpenseSchema)
def read_expense(expense_id):
    """Show one expense"""
    expense = db.session.get(Expense, expense_id) or abort(404, message="Expense not found.")
    return expense


@blp.put("/expenses/<int:expense_id>")
@login_required("influencer", "association")
@blp.arguments(ExpenseSchema)
@blp.response(200, ExpenseSchema)
@blp.doc(security=TOKEN_NEEDED)
def update_expense(data, expense_id):
    """Correct an expense whose receipt is not pending or accepted. The history keeps the old values"""
    expense, campaign = find_expense(expense_id)
    if expense.voided_at:
        abort(409, message="This expense was cancelled.")
    refuse_if_proven(expense)
    if any(receipt.state == "pending" for receipt in expense.receipts):
        abort(409, message="A receipt is waiting for review. Wait for the decision before correcting this.")
    refuse_future(data["spent_on"])
    refuse_overspending(campaign, data["amount_millimes"], replaced=expense.amount_millimes)
    changes = {name: value for name, value in data.items() if getattr(expense, name) != value}
    if changes:
        log(
            campaign,
            "expense_changed",
            expense=expense.id,
            before={name: getattr(expense, name) for name in changes},
            after=changes,
        )
        for name, value in changes.items():
            setattr(expense, name, value)
        db.session.commit()
    return expense


@blp.delete("/expenses/<int:expense_id>")
@login_required("influencer", "association")
@blp.response(204)
@blp.doc(security=TOKEN_NEEDED)
def void_expense(expense_id):
    """Cancel a wrong expense. It stays visible, crossed out"""
    expense, campaign = find_expense(expense_id)
    refuse_if_proven(expense)
    if expense.voided_at is None:
        expense.voided_at = utcnow()
        log(campaign, "expense_cancelled", expense=expense.id, amount_millimes=expense.amount_millimes)
        db.session.commit()
