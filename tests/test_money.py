from conftest import attach, collect, expense_body, spend


def totals(caller, code):
    return caller.get(f"/campaigns/{code}").json["totals"]


def test_only_the_partner_confirms_money(code, lina, association, person, visitor):
    line = visitor.get(f"/campaigns/{code}/collections").json[0]
    path = f"/collections/{line['id']}/confirmation"
    other = person("other@example.com", "association")
    assert lina.put(path).status_code == 403
    assert other.put(path).status_code == 403
    assert association.put(path).status_code == 200
    assert association.put(path).status_code == 200
    assert totals(visitor, code)["confirmed_millimes"] == 1_000_000
    actions = [entry["action"] for entry in visitor.get(f"/campaigns/{code}/history").json["entries"]]
    assert actions.count("collection_confirmed") == 1
    assert lina.delete(f"/collections/{line['id']}").status_code == 409


def test_wrong_collection_is_crossed_out_not_erased(code, lina, visitor):
    wrong = collect(lina, code, 5_000_000)
    assert lina.delete(f"/collections/{wrong['id']}").status_code == 204
    assert lina.delete(f"/collections/{wrong['id']}").status_code == 204
    lines = visitor.get(f"/campaigns/{code}/collections").json
    assert lines[1]["voided_at"] is not None
    assert totals(visitor, code)["collected_millimes"] == 1_000_000


def test_collection_cannot_be_removed_from_under_an_expense(code, lina, visitor):
    spend(lina, code, 400_000)
    line = visitor.get(f"/campaigns/{code}/collections").json[0]
    assert lina.delete(f"/collections/{line['id']}").status_code == 409


def test_dates_are_checked(code, lina):
    body = {"amount_millimes": 1, "channel": "cash"}
    for day in ("2026-01-16", "2026-01-09"):
        answer = lina.post(f"/campaigns/{code}/collections", json={**body, "collected_on": day})
        assert answer.status_code == 422
    answer = lina.post(f"/campaigns/{code}/expenses", json=expense_body(spent_on="2026-01-16"))
    assert answer.status_code == 422


def test_no_more_can_be_spent_than_was_collected(code, lina):
    spend(lina, code, 900_000)
    answer = lina.post(f"/campaigns/{code}/expenses", json=expense_body(100_001))
    assert answer.status_code == 409
    assert "100.000 TND" in answer.json["message"]
    spend(lina, code, 100_000)


def test_expense_can_be_corrected_until_a_receipt_is_sent(code, lina, association, person, visitor):
    expense = spend(lina, code)
    path = f"/expenses/{expense['id']}"
    stranger = person("stranger@example.com", "influencer")
    assert stranger.put(path, json=expense_body(1)).status_code == 403
    assert association.put(path, json=expense_body(1_000_000)).status_code == 200
    assert lina.put(path, json=expense_body(1_000_001)).status_code == 409
    last = visitor.get(f"/campaigns/{code}/history").json["entries"][-1]
    assert last["details"]["before"]["amount_millimes"] == 400_000
    attach(lina, expense["id"])
    assert lina.put(path, json=expense_body(1)).status_code == 409


def test_cancelled_expense_frees_the_money(code, lina, visitor):
    expense = spend(lina, code, 1_000_000)
    assert lina.delete(f"/expenses/{expense['id']}").status_code == 204
    assert totals(visitor, code)["spent_millimes"] == 0
    assert visitor.get(f"/expenses/{expense['id']}").json["voided_at"] is not None
    assert attach(lina, expense["id"]).status_code == 409


def test_money_needs_a_published_campaign(draft, lina):
    body = {"amount_millimes": 1, "collected_on": "2026-01-15", "channel": "cash"}
    assert lina.post(f"/campaigns/{draft['code']}/collections", json=body).status_code == 409


def test_login_is_checked_before_the_body(code, visitor):
    assert visitor.post(f"/campaigns/{code}/expenses", json={}).status_code == 401
