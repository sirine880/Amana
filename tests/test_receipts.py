import pytest
from conftest import attach, pdf, spend


@pytest.fixture
def receipt(code, lina):
    answer = attach(lina, spend(lina, code)["id"], public=pdf(number="hidden"))
    assert answer.status_code == 201, answer.text
    return answer.json


def read(agent, receipt, **changes):
    """Send a reading that matches the expense, apart from the changes."""
    reading = {"amount_millimes": 400_000, "date": "2026-01-15", "vendor": "ATLAS DEMO", "number": "A-1"}
    answer = agent.put(f"/checks/{receipt['check']['id']}/reading", json={**reading, "engine": "test", **changes})
    assert answer.status_code == 200, answer.text
    return answer.json


def codes(check):
    return [flag["code"] for flag in check["flags"]]


def test_original_is_private_and_public_copy_waits_for_the_verifier(receipt, visitor, lina, person, verifier, agent):
    path = f"/receipts/{receipt['id']}"
    stranger = person("stranger@example.com", "influencer")
    assert visitor.get(f"{path}/file").status_code == 401
    assert stranger.get(f"{path}/file").status_code == 403
    for caller in (lina, verifier, agent):
        assert caller.get(f"{path}/file").data == pdf()
    assert visitor.get(f"{path}/public-file").status_code == 404
    verifier.put(f"{path}/review", json={"decision": "accepted"})
    assert visitor.get(f"{path}/public-file").data == pdf(number="hidden")


def test_file_type_is_read_from_the_content(code, lina):
    expense = spend(lina, code)
    assert attach(lina, expense["id"], b"<script>alert(1)</script>").status_code == 415
    assert attach(lina, expense["id"], b"%PDF-" + b"0" * (2 * 1024 * 1024)).status_code == 413


def test_only_the_verifier_decides(receipt, lina, agent, verifier):
    path = f"/receipts/{receipt['id']}/review"
    assert lina.put(path, json={"decision": "accepted"}).status_code == 403
    assert agent.put(path, json={"decision": "accepted"}).status_code == 403
    assert verifier.put(path, json={"decision": "rejected"}).status_code == 422
    assert verifier.put(path, json={"decision": "accepted"}).status_code == 200


def test_rejection_reply_and_new_receipt(receipt, code, lina, verifier, visitor):
    assert attach(lina, receipt["expense_id"]).status_code == 409
    path = f"/receipts/{receipt['id']}"
    verifier.put(f"{path}/review", json={"decision": "rejected", "note": "Not legible."})
    assert verifier.put(f"{path}/review", json={"decision": "accepted"}).status_code == 409
    assert lina.put(f"{path}/reply", json={"reply": "A clearer copy follows."}).status_code == 200
    assert attach(lina, receipt["expense_id"], pdf(number="A-2")).status_code == 201
    shown = visitor.get(f"/campaigns/{code}/expenses").json[0]["receipts"]
    assert [r["state"] for r in shown] == ["rejected", "pending"]
    assert shown[0]["organiser_reply"] == "A clearer copy follows."


def test_accepted_receipt_can_be_withdrawn_if_it_proves_false(receipt, code, verifier, visitor):
    path = f"/receipts/{receipt['id']}/review"
    verifier.put(path, json={"decision": "accepted"})
    verifier.put(path, json={"decision": "rejected", "note": "The vendor denies it."})
    assert visitor.get(f"/campaigns/{code}").json["totals"]["proven_millimes"] == 0


def test_matching_receipt_has_no_flags(receipt, agent):
    assert [job["receipt_id"] for job in agent.get("/checks").json] == [receipt["id"]]
    check = read(agent, receipt)
    assert check["result"] == "match" and check["flags"] == []
    assert agent.get("/checks").json == []


@pytest.mark.parametrize(
    "change, flag",
    [
        ({"amount_millimes": 390_000}, ["amount_differs"]),
        ({"date": "2026-01-14"}, ["date_differs"]),
        ({"date": "2026-01-01"}, ["date_differs", "before_campaign"]),
        ({"vendor": "Another Shop"}, ["vendor_differs"]),
    ],
)
def test_each_difference_is_flagged(receipt, agent, change, flag):
    check = read(agent, receipt, **change)
    assert check["result"] == "attention" and codes(check) == flag


def test_unreadable_receipt_goes_to_a_person(receipt, agent):
    check = read(agent, receipt, amount_millimes=None, date=None, vendor=None, number=None)
    assert check["result"] == "unreadable" and check["flags"] == []


def test_reused_file_and_reused_number_are_flagged(receipt, code, lina, agent):
    read(agent, receipt)
    again = attach(lina, spend(lina, code)["id"]).json
    assert codes(read(agent, again)) == ["same_file"]
    other = attach(lina, spend(lina, code, 200_000)["id"], pdf(200_000)).json
    assert codes(read(agent, other, amount_millimes=200_000)) == ["same_number"]


def test_large_cash_with_an_association_is_flagged(code, lina, agent):
    expense = spend(lina, code, 500_001, payment_method="cash")
    receipt = attach(lina, expense["id"]).json
    assert codes(read(agent, receipt, amount_millimes=500_001)) == ["large_cash"]


def test_flags_are_not_public(receipt, code, agent, visitor):
    read(agent, receipt, amount_millimes=1)
    assert "amount_differs" not in visitor.get(f"/campaigns/{code}/expenses").text
    assert visitor.get(f"/receipts/{receipt['id']}").status_code == 401


def test_agent_can_do_nothing_else(receipt, code, agent, lina, verifier):
    assert agent.post(f"/campaigns/{code}/expenses", json={}).status_code == 403
    assert agent.get("/users/me").status_code == 403
    assert agent.get("/receipts").status_code == 403
    assert lina.get("/checks").status_code == 403
    verifier.put(f"/receipts/{receipt['id']}/review", json={"decision": "accepted"})
    answer = agent.put(f"/checks/{receipt['check']['id']}/reading", json={"engine": "late"})
    assert answer.status_code == 409
