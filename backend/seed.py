"""Fictional demo data. Every person, organisation, vendor and receipt is invented.

Dates are relative to the day the data is created, so each status is present.
"""

import hashlib
from datetime import datetime, time, timedelta

from werkzeug.security import generate_password_hash

from .extensions import db
from .models import Beneficiary, Campaign, Check, Collection, Expense, Receipt, User, utcnow
from .services import log, today


def simple_pdf(lines):
    """A one-page PDF with plain text, written by hand to avoid a dependency."""

    def escape(line):
        return line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")

    text = "BT /F1 13 Tf 60 780 Td 22 TL " + " ".join(f"({escape(line)}) Tj T*" for line in lines) + " ET"
    stream = text.encode("latin-1", "replace")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    output, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    start = len(output)
    output += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    output += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    output += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)
    return output


def receipt_pdf(vendor, number, day, item, amount, public=False):
    return simple_pdf(
        [
            "FICTIONAL RECEIPT - AMANA DEMO",
            "",
            f"Vendor: {vendor}",
            f"Receipt No: {number}",
            f"Date: {day.isoformat()}",
            f"Customer: {'[hidden]' if public else 'Demo Customer'}",
            "",
            f"Item: {item}",
            f"TOTAL: {amount / 1000:.3f} TND",
        ]
    )


def seed(password):
    now = today()
    hashed = generate_password_hash(password)

    def day(offset):
        return now + timedelta(days=offset)

    def moment(offset):
        return min(datetime.combine(day(offset), time(10, 0)), utcnow())

    def user(email, name, role, approved=True):
        row = User(
            email=email,
            display_name=name,
            role=role,
            password_hash=hashed,
            approved_at=utcnow() if approved else None,
        )
        db.session.add(row)
        return row

    user("verifier@example.com", "Demo Verifier", "verifier")
    lina = user("lina@example.com", "Lina Demo", "influencer")
    karim = user("karim@example.com", "Karim Demo", "influencer")
    user("newcomer@example.com", "Newcomer Demo", "influencer", approved=False)
    partner = user("association@example.com", "Association Yasmine (demo)", "association")
    db.session.flush()

    def campaign(code, owner, kind, label, title, description, goal, start, end, deadline, association=None, **more):
        beneficiary = Beneficiary(
            owner_id=owner.id,
            kind=kind,
            public_label=label,
            consent_reference="Demo folder 1" if kind == "person" else None,
        )
        db.session.add(beneficiary)
        db.session.flush()
        row = Campaign(
            code=code,
            owner_id=owner.id,
            association_id=association.id if association else None,
            beneficiary_id=beneficiary.id,
            title=title,
            description=description,
            donation_channel="Bank transfer to the partner association" if association else "Postal transfer",
            goal_millimes=goal * 1000,
            starts_on=day(start),
            ends_on=day(end),
            proof_deadline=day(deadline),
            state="published",
            published_at=moment(start),
            **more,
        )
        db.session.add(row)
        db.session.flush()
        log(
            row,
            "campaign_published",
            role="influencer",
            at=moment(start),
            title=title,
            goal_millimes=row.goal_millimes,
            beneficiary=label,
            donation_channel=row.donation_channel,
            ends_on=row.ends_on,
            proof_deadline=row.proof_deadline,
        )
        return row

    def collect(row, amount, offset, confirmed=False, channel="bank_transfer"):
        line = Collection(
            campaign_id=row.id,
            amount_millimes=amount * 1000,
            collected_on=day(offset),
            channel=channel,
            created_at=moment(offset),
        )
        db.session.add(line)
        db.session.flush()
        log(
            row,
            "collection_declared",
            role="influencer",
            at=moment(offset),
            collection=line.id,
            amount_millimes=line.amount_millimes,
        )
        if confirmed:
            line.confirmed_at, line.confirmed_by_id = moment(offset + 1), row.association_id
            log(
                row,
                "collection_confirmed",
                role="association",
                at=moment(offset + 1),
                collection=line.id,
                amount_millimes=line.amount_millimes,
            )

    def spend(row, vendor, item, amount, offset, category="goods", method="bank_transfer", shown=None, number=None,
              decision=None, note=None, with_receipt=True):
        """`shown` is the amount printed on the receipt when it differs from the declaration."""
        expense = Expense(
            campaign_id=row.id,
            created_by_id=row.owner_id,
            amount_millimes=amount * 1000,
            spent_on=day(offset),
            vendor=vendor,
            description=item,
            category=category,
            payment_method=method,
            created_at=moment(offset),
        )
        db.session.add(expense)
        db.session.flush()
        log(
            row,
            "expense_declared",
            role="influencer",
            at=moment(offset),
            expense=expense.id,
            amount_millimes=expense.amount_millimes,
            vendor=vendor,
        )
        if not with_receipt:
            return
        details = (vendor, number, day(offset), item, (shown or amount) * 1000)
        content = receipt_pdf(*details)
        receipt = Receipt(
            expense=expense,
            original_content=content,
            original_type="application/pdf",
            original_sha256=hashlib.sha256(content).hexdigest(),
            public_content=receipt_pdf(*details, public=True),
            public_type="application/pdf",
            created_at=moment(offset),
        )
        db.session.add(receipt)
        db.session.flush()
        log(
            row,
            "receipt_added",
            role="influencer",
            at=moment(offset),
            expense=expense.id,
            receipt=receipt.id,
            file_sha256=receipt.original_sha256,
        )
        if decision is None:
            db.session.add(Check(receipt_id=receipt.id))
            return
        receipt.state, receipt.review_note, receipt.reviewed_at = decision, note, moment(offset + 2)
        log(
            row,
            f"receipt_{decision}",
            role="verifier",
            at=moment(offset + 2),
            expense=expense.id,
            receipt=receipt.id,
            amount_millimes=expense.amount_millimes,
            note=note,
        )

    permit = {
        "authorisation_status": "authorised",
        "authorisation_reference": "DEMO-001 (fictional)",
        "authorisation_body": "Fictional authority",
    }

    school = campaign(
        "SCHAAL24", lina, "school", "A primary school in the north-west", "Heating for four classrooms",
        "Four electric heaters and their installation before the cold season.", 3000, -80, -45, 20, partner, **permit,
    )
    collect(school, 3200, -50, confirmed=True)
    spend(school, "Atlas Equipment Demo", "Four electric heaters", 2400, -40, number="AE-1041", decision="accepted")
    spend(school, "Atlas Equipment Demo", "Installation", 800, -38, "other", number="AE-1052", decision="accepted")

    clinic = campaign(
        "HSPTAX37", lina, "hospital", "A regional children's ward", "Equipment for a children's ward",
        "Two monitors and small equipment chosen with the ward.", 12000, -60, -10, 25, partner, **permit,
    )
    collect(clinic, 9500, -12, confirmed=True)
    spend(clinic, "Medix Supplies Demo", "First monitor", 4200, -8, "medical", number="MX-220", decision="accepted")
    spend(clinic, "Medix Supplies Demo", "Second monitor", 4200, -6, "medical", number="MX-221", shown=3700)
    spend(clinic, "Carthage Transport Demo", "Delivery", 650, -5, "transport", "cash", number="CT-88")

    family = campaign(
        "FAMKRM52", karim, "person", "A family after a house fire", "Furniture after a house fire",
        "Beds, a fridge and winter clothes.", 5000, -100, -60, -15,
    )
    collect(family, 4100, -62, channel="postal_transfer")
    spend(family, "Dar Meuble Demo", "Beds and mattresses", 1500, -55, number="DM-310", decision="accepted")
    spend(
        family, "Dar Meuble Demo", "Fridge", 1200, -50, number="DM-333", decision="rejected",
        note="The date and the vendor cannot be read. Please send a clearer copy.",
    )

    books = campaign(
        "BKSRUR68", karim, "association", "Rural reading clubs", "Books for rural reading clubs",
        "Two hundred children's books in Arabic and French.", 2500, -12, 18, 60,
    )
    collect(books, 740, -2, channel="mobile_payment")

    db.session.commit()
