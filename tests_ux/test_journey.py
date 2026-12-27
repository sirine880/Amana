"""One complete story in a real browser, from registration to a proven expense.

    pytest tests_ux

It starts its own server on an empty SQLite database. Set UX_OUTPUT to a folder
to keep the screenshots.
"""

import os
import subprocess
import sys
import threading
from datetime import timedelta
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from backend import create_app
from backend.seed import receipt_pdf, seed
from backend.services import today

ROOT = Path(__file__).parent.parent
PASSWORD = "a demo password"
PHONE = {"width": 390, "height": 844}


@pytest.fixture(scope="module")
def output(tmp_path_factory):
    folder = Path(os.environ.get("UX_OUTPUT") or tmp_path_factory.mktemp("ux"))
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    app = create_app(
        {
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path_factory.mktemp('db') / 'ux.db'}",
            "JWT_SECRET_KEY": "ux-secret-that-is-long-enough-for-hs256",
            "AGENT_CLIENT_SECRET": "ux-agent",
            "DEMO_MODE": True,
        }
    )
    with app.app_context():
        seed(PASSWORD)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        yield browser
        browser.close()


@pytest.fixture
def page(browser, site, output):
    context = browser.new_context(
        base_url=site,
        viewport={"width": 1280, "height": 800},
    )
    page = context.new_page()
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda message: problems.append(message.text) if message.type == "error" else None)
    yield page
    context.close()
    # A refused request (401, 409...) is logged by the browser and is expected in some steps.
    assert [p for p in problems if "Failed to load resource" not in p] == []


def shot(page, output, name):
    page.screenshot(path=output / f"{name}.png", full_page=True)


def log_in(page, email):
    page.goto("/account")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()
    page.wait_for_url("**/workspace*")


def log_out(page):
    page.get_by_role("button", name="Log out").click()
    page.wait_for_url("**/")


def test_visitor_reads_the_register(page, output):
    page.goto("/")
    expect(page.locator("#list article")).to_have_count(4)
    shot(page, output, "01-home")
    page.get_by_role("button", name="Proof overdue").click()
    expect(page.locator("#list article")).to_have_count(1)
    page.get_by_role("button", name="All", exact=True).click()
    expect(page.locator("#list article")).to_have_count(4)
    page.get_by_role("searchbox").fill("nothing like this")
    page.get_by_role("button", name="Search").click()
    expect(page.locator("#summary")).to_contain_text("Nothing found")
    page.get_by_role("searchbox").fill("fire")
    page.get_by_role("button", name="Search").click()
    page.get_by_role("link", name="Furniture after a house fire").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Furniture after a house fire")
    expect(page.get_by_text("Full proof not received by")).to_be_visible()
    page.get_by_text("How do we know nobody changed this list?").click()
    expect(page.get_by_text("the links are intact")).to_be_visible()
    shot(page, output, "02-overdue-campaign")
    page.goto("/c/NOTHING1")
    expect(page.get_by_role("heading", level=1)).to_have_text("No campaign has this code")


def test_visitor_follows_the_money(page, output):
    page.goto("/")
    walk = page.locator("#walk")
    for title in ("Your 100 dinars arrive", "Every purchase gets its own line", "A person looks at the paper"):
        walk.get_by_role("button", name="Next step").click()
        expect(walk.get_by_role("heading", name=title)).to_be_visible()
    expect(walk.locator(".coins .proven")).to_have_count(10)
    walk.get_by_role("button", name="What if the proof never comes?").click()
    expect(walk.locator(".coins .empty")).to_have_count(3)
    walk.get_by_role("button", name="Step 2: Collected").click()
    expect(walk.get_by_role("heading", name="Your 100 dinars arrive")).to_be_visible()


def test_visitor_checks_three_receipts(page, output):
    page.goto("/")
    game = page.locator("#game")
    game.get_by_role("button", name="It matches").click()
    expect(game.get_by_text("Yes!")).to_be_visible()
    game.get_by_role("button", name="Next receipt").click()
    game.get_by_role("button", name="It matches").click()  # wrong: the totals differ
    expect(game.get_by_text("Look again.")).to_be_visible()
    expect(game.locator(".differs")).to_have_count(2)
    page.wait_for_load_state("networkidle")
    page.locator("#check").screenshot(path=output / "11-receipt-game.png")
    game.get_by_role("button", name="Next receipt").click()
    game.get_by_role("button", name="Something is off").click()
    game.get_by_role("button", name="See my result").click()
    expect(game.get_by_text("2 out of 3")).to_be_visible()


def test_visitor_chooses_a_role_with_the_keyboard(page):
    page.goto("/")
    page.get_by_role("tab", name="I gave money").focus()
    page.keyboard.press("ArrowRight")
    expect(page.get_by_role("tab", name="I share appeals")).to_be_focused()
    expect(page.get_by_role("tabpanel")).to_contain_text("Lina")


def test_visitor_explores_a_campaign_and_takes_it_away(page, output):
    page.goto("/c/HSPTAX37")
    page.get_by_role("button", name="Spent, not proven yet").click()
    expect(page.locator(".ticket")).to_have_count(2)
    expect(page.locator(".coins .off.proven").first).to_be_visible()
    page.get_by_role("button", name="Not explained yet").click()
    expect(page.get_by_text("450 TND came in, and the organiser has not said yet")).to_be_visible()
    page.get_by_role("button", name="Show all 10 events").click()
    expect(page.locator(".history li")).to_have_count(10)
    with page.expect_download() as calendar:
        page.get_by_role("button", name="Add the proof date to my calendar").click()
    text = Path(calendar.value.path()).read_text()
    assert f"DTSTART;VALUE=DATE:{today() + timedelta(days=25):%Y%m%d}" in text
    with page.expect_download() as story:
        page.get_by_role("button", name="Picture for a story").click()
    story.value.save_as(output / "12-story-picture.png")
    assert (output / "12-story-picture.png").read_bytes()[16:24] == (1080).to_bytes(4) + (1920).to_bytes(4)


def test_developers_page_answers_with_real_data(page, output):
    page.goto("/")
    page.get_by_role("navigation", name="Main").get_by_role("link", name="For developers").click()
    expect(page.get_by_text("in 4 campaigns")).to_be_visible()
    page.get_by_role("button", name="Has anyone altered the history?").click()
    expect(page.get_by_text("No. All 10 lines are still linked.")).to_be_visible()
    shot(page, output, "13-developers")
    page.get_by_role("button", name="What happens if I ask for private data?").click()
    expect(page.get_by_text("Status 401")).to_be_visible()


def test_demo_character_fills_the_login_form(page, output):
    page.goto("/account")
    page.get_by_role("button", name="Mourad checks receipts").click()
    expect(page.get_by_label("Email")).to_have_value("verifier@example.com")
    shot(page, output, "14-login")
    page.keyboard.type(PASSWORD)
    page.keyboard.press("Enter")
    page.wait_for_url("**/workspace")
    expect(page.get_by_role("heading", name="Receipts to review")).to_be_visible()


def test_pages_fit_a_phone(page, output):
    page.set_viewport_size(PHONE)
    for name, path in [("home", "/"), ("campaign", "/c/HSPTAX37"), ("login", "/account"), ("developers", "/developers")]:
        page.goto(path)
        page.wait_for_load_state("networkidle")
        width = page.evaluate("document.documentElement.scrollWidth")
        shot(page, output, f"phone-{name}")
        assert width <= PHONE["width"], f"{path} is {width}px wide"


def test_full_story(page, site, output, tmp_path):
    page.goto("/account#new")
    page.get_by_label("Public name").fill("Sami Demo")
    page.get_by_label("Email").fill("sami@example.com")
    page.get_by_label("Password").fill("short")
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_text("Length must be between 10")).to_be_visible()
    shot(page, output, "03-form-error")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_text("A verifier still has to approve your account")).to_be_visible()

    page.get_by_role("link", name="Beneficiaries").click()
    page.get_by_label("Public description").fill("A village library")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("heading", name="A village library")).to_be_visible()

    page.get_by_role("link", name="New campaign").click()
    page.get_by_label("Title").fill("Shelves for a village library")
    page.get_by_label("Goal in TND").fill("800,5")
    page.get_by_label("Where people give").fill("Bank transfer to the association")
    page.get_by_label("Partner association").select_option(label="Association Yasmine (demo)")
    page.get_by_label("Collection ends").fill(str(today() + timedelta(days=10)))
    page.get_by_label("You will prove everything by").fill(str(today() + timedelta(days=40)))
    shot(page, output, "04-new-campaign")
    page.get_by_role("button", name="Save draft").click()
    page.get_by_role("button", name="Publish").click()
    expect(page.get_by_text("A verifier must approve your account")).to_be_visible()
    code = page.url.rsplit("/", 1)[1]
    log_out(page)

    log_in(page, "verifier@example.com")
    page.get_by_role("link", name="Accounts").click()
    sami = page.locator(".row-top", has_text="Sami Demo")
    sami.get_by_role("button", name="Approve").click()
    expect(sami.get_by_role("button", name="Withdraw approval")).to_be_visible()
    shot(page, output, "05-accounts")
    log_out(page)

    log_in(page, "sami@example.com")
    page.goto(f"/workspace#c/{code}")
    page.get_by_role("button", name="Publish").click()
    page.get_by_text("Declare money collected").click()
    page.get_by_label("Amount in TND").first.fill("500")
    page.get_by_role("button", name="Declare", exact=True).first.click()
    expect(page.get_by_role("heading", name="500 TND", exact=True)).to_be_visible()
    page.get_by_text("Declare an expense").click()
    page.get_by_label("What was bought").fill("Six shelves")
    page.get_by_label("Vendor").fill("Menuiserie Demo")
    spending = page.locator("details", has_text="Declare an expense")
    spending.get_by_label("Amount in TND").fill("450")
    spending.get_by_role("button", name="Declare").click()
    receipt = tmp_path / "receipt.pdf"
    receipt.write_bytes(receipt_pdf("Menuiserie Demo", "M-7", today(), "Six shelves", 430_000))
    page.get_by_text("Send the receipt").click()
    page.get_by_label("Receipt", exact=True).set_input_files(receipt)
    page.get_by_role("button", name="Send", exact=True).click()
    expect(page.get_by_text("Waiting for a verifier")).to_be_visible()
    log_out(page)

    subprocess.run(
        [sys.executable, "-m", "agent.worker", "--once"],
        cwd=ROOT,
        env={**os.environ, "AMANA_API_URL": site, "AGENT_CLIENT_SECRET": "ux-agent", "AGENT_ENGINE": "rules"},
        check=True,
        timeout=60,
    )

    log_in(page, "association@example.com")
    page.get_by_role("link", name="Shelves for a village library").click()
    page.get_by_role("button", name="We received this").click()
    expect(page.get_by_text("Confirmed by the association")).to_be_visible()
    shot(page, output, "06-association")
    log_out(page)

    log_in(page, "verifier@example.com")
    item = page.locator("article", has_text="Six shelves")
    expect(item.get_by_text("The receipt shows 430.000 TND, the declared expense is 450.000 TND.")).to_be_visible()
    page.wait_for_timeout(1500)  # the browser's PDF viewer draws a moment later
    page.screenshot(path=output / "07-review.png")
    item.get_by_label("Your decision").select_option("rejected")
    item.get_by_role("button", name="Record decision").click()
    expect(item.get_by_text("Explain why the receipt is rejected.")).to_be_visible()
    item.get_by_label("Public note").fill("The receipt shows 430 TND, not 450 TND.")
    item.get_by_role("button", name="Record decision").click()
    expect(page.locator("article", has_text="Six shelves")).to_have_count(0)
    log_out(page)

    log_in(page, "sami@example.com")
    page.goto(f"/workspace#c/{code}")
    page.get_by_text("Correct or cancel this expense").click()
    correction = page.locator("details", has_text="Correct or cancel this expense")
    correction.get_by_label("Amount in TND").fill("430")
    correction.get_by_role("button", name="Save correction").click()
    expect(page.get_by_role("heading", name="Six shelves, 430 TND")).to_be_visible()
    page.get_by_text("Send a new receipt").click()
    page.get_by_label("Receipt", exact=True).set_input_files(receipt)
    page.get_by_label("Copy for the public").set_input_files(receipt)
    page.get_by_role("button", name="Send", exact=True).click()
    expect(page.get_by_text("Waiting for a verifier")).to_be_visible()
    shot(page, output, "08-organiser")
    log_out(page)

    log_in(page, "verifier@example.com")
    item = page.locator("article", has_text="Six shelves")
    item.get_by_role("button", name="Record decision").click()
    expect(item.get_by_text("This is needed.")).to_be_visible()  # no decision is chosen in advance
    item.get_by_label("Your decision").select_option("accepted")
    item.get_by_role("button", name="Record decision").click()
    expect(page.locator("article", has_text="Six shelves")).to_have_count(0)
    log_out(page)

    page.goto(f"/c/{code}")
    expect(page.get_by_text("Receipt accepted", exact=False).first).to_be_visible()
    expect(page.locator(".history").get_by_text("corrected")).to_be_visible()
    shot(page, output, "09-public-result")


def test_api_documentation_opens(page, output):
    page.goto("/docs")
    expect(page.get_by_text("Create a campaign, as a private draft")).to_be_visible()
    page.screenshot(path=output / "10-docs.png")
