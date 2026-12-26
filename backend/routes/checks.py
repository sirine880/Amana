"""The agent's work queue."""

from flask_smorest import Blueprint, abort
from sqlalchemy import select

from ..extensions import db
from ..models import Check, Receipt, utcnow
from ..schemas import CheckJobSchema, CheckQuerySchema, CheckSchema, ReadingSchema
from ..services import compare, login_required
from .users import TOKEN_NEEDED

blp = Blueprint("checks", __name__, description="Used by the checking agent, through the MCP server")


@blp.get("/checks")
@login_required("agent", "verifier")
@blp.arguments(CheckQuerySchema, location="query")
@blp.response(200, CheckJobSchema(many=True))
@blp.doc(security=TOKEN_NEEDED)
def list_checks(filters):
    """List receipts waiting for the agent, oldest first"""
    return db.session.scalars(
        select(Check).join(Receipt).where(Check.state == filters["state"]).order_by(Check.id).limit(50)
    ).all()


@blp.put("/checks/<int:check_id>/reading")
@login_required("agent")
@blp.arguments(ReadingSchema)
@blp.response(200, CheckSchema)
@blp.doc(security=TOKEN_NEEDED)
def submit_reading(data, check_id):
    """Send what was read on the receipt (agent)

    The API compares the reading with the declared expense and stores the flags.
    The agent does not choose the flags and cannot accept a receipt.
    """
    check = db.session.get(Check, check_id) or abort(404, message="Check not found.")
    if check.receipt.state != "pending":
        abort(409, message="A verifier has already decided on this receipt.")
    check.read_amount_millimes = data["amount_millimes"]
    check.read_date = data["date"]
    check.read_vendor = data["vendor"]
    check.read_number = data["number"]
    check.agent_note = data["note"]
    check.engine = data["engine"]
    check.result, check.flags = compare(check)
    check.state = "done"
    check.finished_at = utcnow()
    db.session.commit()
    return check
