"""The agent and the MCP server, against a real API over HTTP.

The language model is replaced by a scripted one: these tests check our code
around the model, not how well a real model reads.
"""

import asyncio
import json
import threading

import httpx2
import pytest
from anthropic import AsyncAnthropic
from conftest import attach, spend
from mcp import Client
from werkzeug.serving import make_server

from agent import rules, worker
from backend.seed import simple_pdf
from mcp_server import server as mcp_server


@pytest.fixture
def connected(app, monkeypatch, tmp_path):
    """Serve the test app on a real port and point the MCP server at it."""
    server = make_server("127.0.0.1", 0, app)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(mcp_server, "API_URL", f"http://127.0.0.1:{server.server_port}/api/v1")
    monkeypatch.setattr(mcp_server, "api", mcp_server.Api())
    monkeypatch.setenv("AGENT_CLIENT_SECRET", "agent-secret")
    yield
    server.shutdown()


@pytest.fixture
def receipt(code, lina):
    return attach(lina, spend(lina, code)["id"]).json


def run(steps):
    async def session():
        async with Client(mcp_server.server) as client:
            return await steps(client)

    return asyncio.run(session())


def result(lina, receipt):
    from backend.extensions import db

    db.session.expire_all()
    return lina.get(f"/receipts/{receipt['id']}").json["check"]


def test_rules_read_french_and_english_receipts():
    assert rules.read("Fournisseur: Dar Demo\nFacture N° 12/B\n05/01/2026\nTotal HT 10,000\nTotal TTC : 11,900 TND") == {
        "vendor": "Dar Demo",
        "receipt_number": "12/B",
        "receipt_date": "2026-01-05",
        "amount_millimes": 11_900,
    }
    assert rules.read("Subtotal: 5.000\nTOTAL: 1 250.5 TND")["amount_millimes"] == 1_250_500
    assert rules.read("Date: 2026-13-45, thank you") == {}


def test_assistant_can_ask_what_happened_to_the_money(connected, code):
    async def steps(client):
        found = await client.call_tool("search_campaigns", {"words": "heating"})
        detail = await client.call_tool("explain_campaign", {"code": code.lower()})
        bad = await client.call_tool("explain_campaign", {"code": "../users"})
        return found, detail, bad

    found, detail, bad = run(steps)
    assert found.structured_content["result"][0]["code"] == code
    assert json.loads(detail.content[0].text)["campaign"]["totals"]["collected_millimes"] == 1_000_000
    assert bad.is_error


def test_rules_engine_reports_through_mcp(connected, receipt, lina):
    run(lambda client: worker.work(client, worker.read_with_rules, {}))
    check = result(lina, receipt)
    assert (check["result"], check["engine"]) == ("match", "rules")


def test_scan_without_text_is_left_to_a_person(connected, code, lina):
    receipt = attach(lina, spend(lina, code)["id"], simple_pdf([])).json
    run(lambda client: worker.work(client, worker.read_with_rules, {}))
    assert result(lina, receipt)["result"] == "unreadable"


def test_agent_stops_after_three_failures(connected, receipt, lina):
    async def broken(client, job):
        raise RuntimeError("no answer")

    async def steps(client):
        tries = {}
        for _ in range(3):
            await worker.work(client, broken, tries)

    run(steps)
    check = result(lina, receipt)
    assert check["result"] == "unreadable" and "failed 3 times" in check["agent_note"]


def test_claude_engine_runs_the_tool_loop(connected, receipt, lina):
    """A scripted model opens the receipt, reports a wrong total, then stops."""
    requests = []

    def answer(content, reason):
        return httpx2.Response(
            200,
            json={
                "id": f"msg_{len(requests)}", "type": "message", "role": "assistant", "model": worker.MODEL,
                "content": content, "stop_reason": reason, "stop_sequence": None,
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )

    def model(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            use = {"name": "read_receipt", "input": {"receipt_id": receipt["id"]}}
        elif len(requests) == 2:
            use = {
                "name": "submit_reading",
                "input": {"check_id": receipt["check"]["id"], "engine": worker.MODEL, "amount_millimes": 1000},
            }
        else:
            return answer([{"type": "text", "text": "Done."}], "end_turn")
        return answer([{"type": "tool_use", "id": f"toolu_{len(requests)}", **use}], "tool_use")

    scripted = AsyncAnthropic(
        api_key="test", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(model))
    )

    async def read(client, job):
        await worker.read_with_claude(client, job, scripted)

    run(lambda client: worker.work(client, read, {}))
    assert {tool["name"] for tool in requests[0]["tools"]} == {"read_receipt", "submit_reading"}
    assert "TOTAL: 400.000 TND" in json.dumps(requests[1]["messages"])
    check = result(lina, receipt)
    assert check["engine"] == worker.MODEL
    assert [flag["code"] for flag in check["flags"]] == ["amount_differs"]
