from backend.seed import seed


def test_documentation_covers_every_endpoint(app):
    paths = app.test_client().get("/openapi.json").json["paths"]
    operations = [op for path in paths.values() for name, op in path.items() if name != "parameters"]
    assert len(operations) == 40
    assert all(operation.get("summary") for operation in operations)
    assert app.test_client().get("/docs").status_code == 200


def test_demo_data_shows_the_main_statuses(app, visitor):
    seed("a demo password")
    found = visitor.get("/campaigns").json
    assert {c["status"] for c in found["items"]} == {"complete", "awaiting_proof", "overdue", "collecting"}
    for campaign in found["items"]:
        assert visitor.get(f"/campaigns/{campaign['code']}/history").json["intact"] is True


def test_public_data_can_be_read_from_other_sites(visitor):
    assert visitor.get("/stats").headers["Access-Control-Allow-Origin"] == "*"
