import pytest
from conftest import attach, campaign_body, collect, pdf, spend
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend.extensions import db


def status(caller, code):
    return caller.get(f"/campaigns/{code}").json["status"]


def test_beneficiary_crud(lina, person):
    created = lina.post("/beneficiaries", json={"kind": "school", "public_label": "A school"})
    assert created.status_code == 201
    path = f"/beneficiaries/{created.json['id']}"
    assert lina.get("/beneficiaries").json == [created.json]
    changed = lina.put(path, json={"kind": "hospital", "public_label": "A ward"})
    assert changed.json["public_label"] == "A ward"
    stranger = person("stranger@example.com", "influencer")
    assert stranger.get(path).status_code == 404
    assert lina.delete(path).status_code == 204
    assert lina.get(path).status_code == 404


def test_person_needs_recorded_consent(lina):
    body = {"kind": "person", "public_label": "A family"}
    assert lina.post("/beneficiaries", json=body).status_code == 422
    assert lina.post("/beneficiaries", json={**body, "consent_reference": "Folder 3"}).status_code == 201


def test_draft_is_private(draft, lina, association, visitor, person):
    path = f"/campaigns/{draft['code']}"
    stranger = person("stranger@example.com", "influencer")
    assert visitor.get(path).status_code == 404
    assert stranger.get(path).status_code == 404
    assert stranger.put(path, json=draft["body"]).status_code == 404
    assert lina.get(path).json["status"] == "draft"
    assert association.get(path).status_code == 200
    assert visitor.get("/campaigns").json["total"] == 0
    assert lina.get("/campaigns?mine=true").json["total"] == 1
    assert visitor.get("/campaigns?mine=true").status_code == 401


def test_draft_can_change_and_be_deleted(draft, lina):
    path = f"/campaigns/{draft['code']}"
    assert lina.put(path, json={**draft["body"], "goal_millimes": 5}).json["goal_millimes"] == 5
    assert lina.delete(path).status_code == 204
    assert lina.get(path).status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"goal_millimes": 0},
        {"goal_millimes": "100"},
        {"ends_on": "2026-01-01"},
        {"proof_deadline": "2026-01-31"},
        {"title": "   "},
        {"authorisation_status": "authorised"},
        {"association_id": 9999},
        {"beneficiary_id": 9999},
        {"unknown": 1},
    ],
)
def test_bad_campaign_is_refused(draft, lina, change):
    assert lina.post("/campaigns", json={**draft["body"], **change}).status_code == 422


def test_unapproved_account_cannot_publish(clock, person):
    newcomer = person("newcomer@example.com", "influencer", approved=False)
    beneficiary = newcomer.post("/beneficiaries", json={"kind": "school", "public_label": "S"}).json
    code = newcomer.post("/campaigns", json=campaign_body(beneficiary["id"])).json["code"]
    assert newcomer.put(f"/campaigns/{code}/publication").status_code == 403


def test_publication_is_idempotent_and_locks_the_promise(draft, lina, visitor):
    path = f"/campaigns/{draft['code']}"
    assert lina.put(f"{path}/publication").status_code == 200
    assert lina.put(f"{path}/publication").status_code == 200
    assert len(visitor.get(f"{path}/history").json["entries"]) == 1
    answer = lina.put(path, json={**draft["body"], "goal_millimes": 1, "proof_deadline": "2027-01-01"})
    assert answer.status_code == 409
    assert "goal_millimes, proof_deadline" in answer.json["message"]
    assert lina.put(path, json={**draft["body"], "title": "Better title"}).status_code == 200
    last = visitor.get(f"{path}/history").json["entries"][-1]
    assert last["details"]["before"] == {"title": "Heating for a school"}
    assert last["details"]["after"] == {"title": "Better title"}
    assert lina.delete(path).status_code == 409
    beneficiary = draft["body"]["beneficiary_id"]
    answer = lina.put(f"/beneficiaries/{beneficiary}", json={"kind": "other", "public_label": "Me"})
    assert answer.status_code == 409


def test_public_page_hides_private_fields(code, visitor):
    page = visitor.get(f"/campaigns/{code}").text
    assert "lina@example.com" not in page
    assert "consent" not in page


def test_status_follows_the_calendar(code, clock, lina, visitor, verifier):
    assert status(visitor, code) == "collecting"
    clock("2026-02-01")
    assert status(visitor, code) == "awaiting_proof"
    clock("2026-02-28")
    assert status(visitor, code) == "awaiting_proof"
    clock("2026-03-01")
    assert status(visitor, code) == "overdue"
    receipt = attach(lina, spend(lina, code, 1_000_000)["id"]).json
    assert status(visitor, code) == "overdue"
    verifier.put(f"/receipts/{receipt['id']}/review", json={"decision": "accepted"})
    assert status(visitor, code) == "complete"


def test_silence_becomes_overdue_but_declaring_zero_completes(draft, clock, lina, visitor):
    code = draft["code"]
    lina.put(f"/campaigns/{code}/publication")
    clock("2026-03-01")
    assert status(visitor, code) == "overdue"
    collect(lina, code, 0)
    assert status(visitor, code) == "complete"


def test_cancelling_does_not_erase_the_money(code, lina, visitor, verifier):
    answer = lina.put(f"/campaigns/{code}/cancellation", json={"reason": "The school was closed."})
    assert answer.json["status"] == "awaiting_proof"
    refund = spend(lina, code, 1_000_000, category="refund")
    receipt = attach(lina, refund["id"]).json
    verifier.put(f"/receipts/{receipt['id']}/review", json={"decision": "accepted"})
    assert status(visitor, code) == "cancelled"


def test_search_filter_and_pages(code, visitor):
    assert visitor.get("/campaigns?q=heating").json["total"] == 1
    assert visitor.get("/campaigns?q=LINA").json["total"] == 1
    assert visitor.get(f"/campaigns?q={code.lower()}").json["total"] == 1
    assert visitor.get("/campaigns?q=%25").json["total"] == 0
    assert visitor.get("/campaigns?status=collecting").json["total"] == 1
    assert visitor.get("/campaigns?status=overdue").json["total"] == 0
    second = visitor.get("/campaigns?page=2&page_size=1").json
    assert second["items"] == [] and second["total"] == 1
    assert visitor.get("/stats").json["collected_millimes"] == 1_000_000


def test_qr_code_is_an_svg(code, visitor):
    answer = visitor.get(f"/campaigns/{code}/qr")
    assert answer.mimetype == "image/svg+xml" and b"<svg" in answer.data


def test_database_refuses_to_change_history(code, visitor):
    for statement in ("UPDATE history SET action = 'x'", "DELETE FROM history"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.session.execute(text(statement))
        db.session.rollback()
    assert visitor.get(f"/campaigns/{code}/history").json["intact"] is True


def test_tampering_behind_the_database_rules_is_detected(code, visitor):
    if db.engine.dialect.name == "sqlite":
        db.session.execute(text("DROP TRIGGER history_no_update"))
    else:
        db.session.execute(text("DROP TRIGGER history_append_only ON history"))
    db.session.execute(text("UPDATE history SET details = '{}' WHERE seq = 1"))
    db.session.commit()
    assert visitor.get(f"/campaigns/{code}/history").json["intact"] is False


def test_unknown_campaign_is_404(visitor):
    answer = visitor.get("/campaigns/NOPE")
    assert answer.status_code == 404
    assert answer.json["message"] == "Campaign not found."


def test_file_helper_is_a_pdf():
    assert pdf().startswith(b"%PDF-")
