"""Receipts: upload, private download, public copy, review and reply."""

import hashlib

from flask import Response, current_app
from flask_smorest import Blueprint, abort
from sqlalchemy import select

from ..extensions import db
from ..models import Check, Receipt, utcnow
from ..schemas import (
    ReceiptQuerySchema,
    ReceiptSchema,
    ReplySchema,
    ReviewItemSchema,
    ReviewSchema,
    UploadSchema,
)
from ..services import current_role, current_user, get_campaign, is_member, log, login_required
from .money import find_expense
from .users import TOKEN_NEEDED

blp = Blueprint("receipts", __name__, description="Prove an expense")

# The first bytes of a file say what it really is, whatever its name claims.
SIGNATURES = {b"%PDF-": "application/pdf", b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}


def read_upload(upload):
    limit = current_app.config["MAX_FILE_BYTES"]
    content = upload.read(limit + 1)
    if len(content) > limit:
        abort(413, message="A file can be 2 MB at most.")
    for signature, mime_type in SIGNATURES.items():
        if content.startswith(signature):
            return content, mime_type
    abort(415, message="Send a PDF, PNG or JPEG file.")


def find_receipt(receipt_id):
    return db.session.get(Receipt, receipt_id) or abort(404, message="Receipt not found.")


def find_private_receipt(receipt_id):
    """The verifier, the agent and the campaign's members may see the original."""
    receipt = find_receipt(receipt_id)
    if current_role() not in ("verifier", "agent") and not is_member(receipt.expense.campaign, current_user()):
        abort(403, message="Only the people who work on this campaign can see the original.")
    return receipt


def send(content, mime_type, name):
    headers = {"Content-Disposition": f'inline; filename="{name}"'}
    return Response(content, mimetype=mime_type, headers=headers)


@blp.post("/expenses/<int:expense_id>/receipts")
@login_required("influencer", "association")
@blp.arguments(UploadSchema, location="files")
@blp.response(201, ReceiptSchema)
@blp.doc(security=TOKEN_NEEDED)
def upload(files, expense_id):
    """Attach a receipt to an expense

    The original stays private. The agent's check is queued at the same time.
    """
    expense, campaign = find_expense(expense_id)
    if expense.voided_at:
        abort(409, message="This expense was cancelled.")
    if any(receipt.state != "rejected" for receipt in expense.receipts):
        abort(409, message="This expense already has a receipt that is waiting or accepted.")
    content, mime_type = read_upload(files["file"])
    receipt = Receipt(
        expense=expense,
        original_content=content,
        original_type=mime_type,
        original_sha256=hashlib.sha256(content).hexdigest(),
        check=Check(),
    )
    if "public_file" in files:
        receipt.public_content, receipt.public_type = read_upload(files["public_file"])
    db.session.add(receipt)
    db.session.flush()
    log(campaign, "receipt_added", expense=expense.id, receipt=receipt.id, file_sha256=receipt.original_sha256)
    db.session.commit()
    return receipt


@blp.get("/receipts")
@login_required("verifier")
@blp.arguments(ReceiptQuerySchema, location="query")
@blp.response(200, ReviewItemSchema(many=True))
@blp.doc(security=TOKEN_NEEDED)
def list_receipts(filters):
    """List receipts to review, oldest first (verifier)"""
    query = select(Receipt).order_by(Receipt.id).limit(200)
    if "state" in filters:
        query = query.where(Receipt.state == filters["state"])
    receipts = db.session.scalars(query).all()
    return [receipt for receipt in receipts if receipt.expense.voided_at is None]


@blp.get("/receipts/<int:receipt_id>")
@login_required()
@blp.response(200, ReviewItemSchema)
@blp.doc(security=TOKEN_NEEDED)
def read(receipt_id):
    """Show a receipt with its check (members, verifier, agent)"""
    return find_private_receipt(receipt_id)


@blp.get("/receipts/<int:receipt_id>/file")
@login_required()
@blp.response(200, content_type="application/octet-stream", description="The original file")
@blp.doc(security=TOKEN_NEEDED)
def original_file(receipt_id):
    """Download the original receipt (members, verifier, agent)"""
    receipt = find_private_receipt(receipt_id)
    return send(receipt.original_content, receipt.original_type, f"receipt-{receipt.id}")


@blp.get("/receipts/<int:receipt_id>/public-file")
@blp.response(200, content_type="application/octet-stream", description="The copy with personal details hidden")
def public_file(receipt_id):
    """Download the public copy (everyone)

    It becomes public once a verifier has accepted the receipt.
    """
    receipt = find_receipt(receipt_id)
    if receipt.public_type is None or receipt.state != "accepted":
        abort(404, message="This receipt has no public copy.")
    return send(receipt.public_content, receipt.public_type, f"receipt-{receipt.id}-public")


@blp.put("/receipts/<int:receipt_id>/review")
@login_required("verifier")
@blp.arguments(ReviewSchema)
@blp.response(200, ReceiptSchema)
@blp.doc(security=TOKEN_NEEDED)
def review(data, receipt_id):
    """Accept or reject a receipt (verifier). The agent can never do this

    An accepted receipt can still be rejected later, for example when it turns
    out to be false. The history shows both decisions.
    """
    receipt = find_receipt(receipt_id)
    campaign = get_campaign(receipt.expense.campaign.code, lock=True)
    db.session.refresh(receipt)
    if receipt.expense.voided_at:
        abort(409, message="The organiser cancelled this expense.")
    if receipt.state == data["decision"]:
        return receipt
    if receipt.state == "rejected":
        abort(409, message="This receipt was rejected. The organiser has to send a new one.")
    receipt.state = data["decision"]
    receipt.review_note = data["note"]
    receipt.reviewed_at = utcnow()
    receipt.reviewed_by_id = current_user().id
    log(
        campaign,
        f"receipt_{receipt.state}",
        expense=receipt.expense_id,
        receipt=receipt.id,
        amount_millimes=receipt.expense.amount_millimes,
        note=receipt.review_note,
    )
    db.session.commit()
    return receipt


@blp.put("/receipts/<int:receipt_id>/reply")
@login_required("influencer", "association")
@blp.arguments(ReplySchema)
@blp.response(200, ReceiptSchema)
@blp.doc(security=TOKEN_NEEDED)
def reply(data, receipt_id):
    """Answer a flag or a rejection. The answer is public"""
    receipt = find_private_receipt(receipt_id)
    if receipt.organiser_reply != data["reply"]:
        campaign = get_campaign(receipt.expense.campaign.code, lock=True)
        receipt.organiser_reply = data["reply"]
        log(campaign, "organiser_replied", receipt=receipt.id, reply=receipt.organiser_reply)
        db.session.commit()
    return receipt
