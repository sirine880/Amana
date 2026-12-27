import { api } from "./api.js";
import { bubble, celebrate, coins, day, download, face, frame, h, moment, notice, picture, show, statusText, tnd, toast, words } from "./ui.js";

const main = document.getElementById("main");
const code = decodeURIComponent(location.pathname.split("/").pop()).toUpperCase();

const HISTORY = {
  campaign_published: () => "Campaign published",
  campaign_changed: (d) => `Text changed: ${Object.keys(d.after).map((name) => words(name).toLowerCase()).join(", ")}`,
  campaign_cancelled: (d) => `Campaign cancelled: ${d.reason}`,
  collection_declared: (d) => `${tnd(d.amount_millimes)} declared as collected`,
  collection_confirmed: (d) => `${tnd(d.amount_millimes)} confirmed as received`,
  collection_cancelled: (d) => `Line of ${tnd(d.amount_millimes)} collected was cancelled`,
  expense_declared: (d) => `${tnd(d.amount_millimes)} declared as spent at ${d.vendor}`,
  expense_changed: (d) => `Expense ${d.expense} corrected`,
  expense_cancelled: (d) => `Expense of ${tnd(d.amount_millimes)} cancelled`,
  receipt_added: (d) => `Receipt sent for expense ${d.expense}`,
  receipt_accepted: (d) => `Receipt accepted for ${tnd(d.amount_millimes)}`,
  receipt_rejected: (d) => `Receipt not accepted: ${d.note}`,
  organiser_replied: (d) => `Organiser replied: ${d.reply}`,
};
const PEOPLE = { influencer: "organiser", association: "association", verifier: "verifier" };

const AUTHORISATION = {
  not_provided: "Not provided by the organiser",
  authorised: "Own permit",
  licensed_platform: "Licensed platform",
};

const fact = (name, ...value) => h("div", {}, h("dt", {}, name), h("dd", {}, ...value));

const STAMPS = { pending: "Receipt being checked", accepted: "Receipt accepted", rejected: "Receipt not accepted" };

/** One expense, drawn as the paper it should come with. */
function ticket(expense) {
  const receipt = expense.receipts.at(-1);
  const state = expense.voided_at ? "voided" : receipt?.state || "none";
  return h(
    "article",
    { class: `ticket ${state}` },
    h("h3", { class: "strike" }, expense.description),
    h("div", { class: "quiet" }, `${expense.vendor}, ${day(expense.spent_on)}`),
    h("div", { class: "amount strike" }, tnd(expense.amount_millimes)),
    h("div", { class: "stamp" }, expense.voided_at ? "Cancelled by the organiser" : STAMPS[state] || "No receipt yet"),
    state === "accepted" && receipt.has_public_copy &&
      h("div", {}, h("a", { href: `/api/v1/receipts/${receipt.id}/public-file`, target: "_blank", rel: "noopener" }, "Open the receipt")),
    receipt?.review_note && h("p", { class: "reply" }, `Verifier: ${receipt.review_note}`),
    receipt?.organiser_reply && h("p", { class: "reply" }, `Organiser: ${receipt.organiser_reply}`),
  );
}

function person(user) {
  const name = user.public_profile_url
    ? h("a", { href: user.public_profile_url, rel: "noopener nofollow" }, user.display_name)
    : user.display_name;
  return [name, user.approved ? "" : " (account not approved at present)"];
}

/** Every coin is a share of the money. Choosing a colour shows the purchases behind it. */
function moneySection(campaign, collections, expenses) {
  const { collected_millimes: collected, confirmed_millimes: confirmed, spent_millimes: spent, proven_millimes: proven } = campaign.totals;
  const purse = coins(campaign.totals, 50, true);
  const tickets = h("div", { class: "tickets" });
  const title = h("h2", { "aria-live": "polite" });
  const isProven = (expense) => expense.receipts.at(-1)?.state === "accepted";
  const groups = [
    ["proven", "Spent and proven", proven, "Proven purchases", (e) => !e.voided_at && isProven(e)],
    ["spent", "Spent, not proven yet", spent - proven, "Purchases still to prove", (e) => !e.voided_at && !isProven(e)],
    ["empty", "Not explained yet", collected - spent, "Money not explained yet", () => false],
  ];
  let chosen = null;
  const buttons = groups.map(([key, name, amount]) =>
    h("button", { type: "button", "aria-pressed": false, onclick: () => choose(chosen === key ? null : key) }, h("span", { class: `key ${key}` }), name, h("b", {}, tnd(amount))),
  );
  function choose(key) {
    chosen = key;
    buttons.forEach((button, n) => button.setAttribute("aria-pressed", groups[n][0] === key));
    for (const coin of purse.children) coin.classList.toggle("off", key !== null && !coin.classList.contains(key));
    const group = groups.find(([name]) => name === key);
    const shown = group ? expenses.filter(group[4]) : expenses;
    title.textContent = group ? group[3] : "What the money bought";
    const nothing = { proven: "No receipt has been accepted yet.", spent: "Nothing is waiting for proof.", empty: collected > spent ? `${tnd(collected - spent)} came in, and the organiser has not said yet what it was used for.` : "Every dinar has an explanation." };
    show(tickets, shown.length ? shown.map(ticket) : h("p", {}, key ? nothing[key] : "No purchase declared yet."));
  }
  choose(null);
  const each = collected ? `One coin is about ${tnd(Math.round(collected / 50 / 1000) * 1000 || collected / 50)}. Press a line to see what is behind it.` : "No money has been declared yet, so every coin is empty.";
  return [
    h(
      "section",
      { class: "money" },
      h("div", {}, h("h2", {}, collected ? `${tnd(collected)} came in` : "Nothing came in yet"), h("p", { class: "quiet" }, each), h("div", { class: "plus" }, purse)),
      h("div", {}, h("div", { class: "legend" }, buttons), campaign.association && h("p", { class: "plus" }, `The association confirmed that it received ${tnd(confirmed)}.`)),
    ),
    h("section", {}, title, tickets),
    h(
      "section",
      {},
      h("h2", {}, "Where it came from"),
      collections.length
        ? h(
            "table",
            { class: "stack" },
            h("thead", {}, h("tr", {}, h("th", {}, "Date"), h("th", {}, "How it was given"), h("th", {}, "Who says so"), h("th", { class: "number" }, "Amount"))),
            h(
              "tbody",
              {},
              collections.map((line) =>
                h(
                  "tr",
                  { class: line.voided_at && "voided" },
                  h("td", {}, day(line.collected_on)),
                  h("td", {}, words(line.channel)),
                  h("td", {}, line.voided_at ? "Cancelled by the organiser" : line.confirmed_at ? "The organiser, and the association confirms it" : "Only the organiser so far"),
                  h("td", { class: "number strike" }, tnd(line.amount_millimes)),
                ),
              ),
            ),
          )
        : h("p", { class: "quiet" }, "No amount declared yet."),
    ),
  ];
}

// --- Things to take away ---------------------------------------------------------

/** An all-day event on the day the organiser promised the proof. */
function calendarFile(campaign) {
  const compact = (date) => date.toISOString().slice(0, 10).replaceAll("-", "");
  const start = new Date(`${campaign.proof_deadline}T00:00:00Z`);
  const safe = (text) => text.replace(/([\\;,])/g, "\\$1").replace(/\n/g, "\\n");
  const lines = [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Amana//Campaign//EN", "BEGIN:VEVENT",
    `UID:${campaign.code}@amana`, `DTSTAMP:${new Date().toISOString().replace(/[-:]|\.\d+/g, "")}`,
    `DTSTART;VALUE=DATE:${compact(start)}`, `DTEND;VALUE=DATE:${compact(new Date(+start + 864e5))}`,
    `SUMMARY:${safe(`Proof promised: ${campaign.title}`)}`, `URL:${location.origin}/c/${campaign.code}`, "END:VEVENT", "END:VCALENDAR", "",
  ];
  download(new Blob([lines.join("\r\n")], { type: "text/calendar" }), `amana-${campaign.code}.ics`);
  toast(`Saved. Open the file to add ${day(campaign.proof_deadline)} to your calendar.`);
}

const loadImage = (src) =>
  new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("The picture could not be made."));
    image.src = src;
  });

/** A 1080 by 1920 picture with the result and the code, ready for a story. */
async function storyImage(campaign) {
  const canvas = h("canvas", { width: 1080, height: 1920 });
  const pen = canvas.getContext("2d");
  const { collected_millimes: collected, proven_millimes: proven } = campaign.totals;
  const [qr, scene, gold] = await Promise.all([loadImage(`/api/v1/campaigns/${campaign.code}/qr`), loadImage(`/static/img/kind-${campaign.beneficiary.kind}.svg`), loadImage("/static/img/coin-gold.svg"), document.fonts.load('600 90px "Fredoka"')]);
  const circle = (x, y, r, color) => (pen.beginPath(), pen.arc(x, y, r, 0, 7), (pen.fillStyle = color), pen.fill());
  const write = (text, y, size, font = "Fredoka", weight = 600) => {
    pen.font = `${weight} ${size}px "${font}"`;
    let line = "";
    for (const word of text.split(" ")) {
      if (line && pen.measureText(`${line} ${word}`).width > 900) {
        pen.fillText(line, 90, y);
        y += size * 1.1;
        line = word;
      } else line = line ? `${line} ${word}` : word;
    }
    pen.fillText(line, 90, y);
    return y + size * 1.1;
  };
  pen.fillStyle = "#3fae72";
  pen.fillRect(0, 0, 1080, 1920);
  circle(980, 160, 380, "#38a168");
  circle(60, 1760, 460, "#38a168");
  pen.drawImage(gold, 90, 130, 110, 110);
  pen.fillStyle = "#143329";
  pen.font = '600 76px "Fredoka"';
  pen.fillText("Amana", 225, 212);
  pen.fillStyle = "#ffcf45";
  pen.beginPath();
  pen.roundRect(90, 310, 900, 520, 260);
  pen.fill();
  pen.drawImage(scene, 265, 365, 550, (550 * scene.height) / scene.width);
  pen.fillStyle = "#143329";
  let y = write(campaign.title, 960, 88);
  y = write(collected ? `${tnd(proven)} proven of ${tnd(collected)} collected` : "Nothing collected yet", y + 20, 52, "Readex Pro", 400);
  write(statusText(campaign).textContent, y + 5, 52, "Readex Pro", 400);
  pen.fillStyle = "#fff";
  pen.beginPath();
  pen.roundRect(90, 1430, 360, 360, 40);
  pen.fill();
  pen.drawImage(qr, 110, 1450, 320, 320);
  pen.fillStyle = "#143329";
  pen.font = '600 60px "Fredoka"';
  pen.fillText("Check it yourself", 500, 1590);
  pen.font = '400 38px "Readex Pro"';
  pen.fillText(`Code ${campaign.code}`, 500, 1660);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  download(blob, `amana-${campaign.code}-story.png`);
  celebrate("Your story picture is ready.");
}

function followSection(campaign) {
  const address = `${location.origin}/c/${campaign.code}`;
  const problem = h("div", {});
  const make = async () => {
    try {
      show(problem);
      await storyImage(campaign);
    } catch (error) {
      show(problem, notice(error.message, true));
    }
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(address);
      toast("Link copied.");
    } catch {
      show(problem, notice(`Copy this address: ${address}`));
    }
  };
  return h(
    "section",
    { class: "follow" },
    h("img", { class: "qr", src: `/api/v1/campaigns/${campaign.code}/qr`, alt: "QR code that opens this page" }),
    h(
      "div",
      {},
      h("h2", {}, "Keep an eye on it"),
      h("p", {}, `The code opens this page. Its short name is ${campaign.code}.`),
      h(
        "div",
        { class: "buttons" },
        ["collecting", "awaiting_proof"].includes(campaign.status) && h("button", { type: "button", onclick: () => calendarFile(campaign) }, "Add the proof date to my calendar"),
        h("button", { type: "button", class: "plain", onclick: copy }, "Copy the link"),
        h("button", { type: "button", class: "plain", onclick: make }, "Picture for a story"),
      ),
      problem,
    ),
  );
}

function historySection(history) {
  const entries = history.entries.toReversed();
  const list = h("ol", { class: "history" });
  const button = h("button", { type: "button", class: "plain", onclick: () => draw(entries.length) }, `Show all ${entries.length} events`);
  const draw = (count) => {
    show(
      list,
      entries.slice(0, count).map((entry) =>
        h("li", { class: entry.action }, h("time", { class: "quiet", datetime: entry.at }, moment(entry.at)), HISTORY[entry.action]?.(entry.details) ?? words(entry.action), " ", h("span", { class: "quiet" }, `(${PEOPLE[entry.actor_role]})`)),
      ),
    );
    button.hidden = count >= entries.length;
  };
  draw(5);
  return h(
    "section",
    {},
    h("h2", {}, "What happened, latest first"),
    list,
    button,
    h(
      "details",
      {},
      h("summary", {}, "How do we know nobody changed this list?"),
      h("p", {}, "Each line gets a fingerprint made from its own text and the fingerprint of the line before it. Change one old line, and every fingerprint after it stops matching."),
      h("p", {}, history.intact ? "Checked just now: the links are intact." : "Checked just now: the links are broken. An entry was altered after it was written."),
      h("ol", {}, history.entries.map((entry) => h("li", {}, h("code", { title: entry.hash }, entry.hash.slice(0, 16)), ` ${words(entry.action)}`))),
    ),
  );
}

async function load() {
  const path = `/campaigns/${encodeURIComponent(code)}`;
  const [campaign, collections, expenses, history] = await Promise.all([
    api.get(path),
    api.get(`${path}/collections`),
    api.get(`${path}/expenses`),
    api.get(`${path}/history`),
  ]);
  document.title = `${campaign.title} | Amana`;

  show(
    document.getElementById("head"),
    h(
      "div",
      { class: "wrap" },
      h(
        "div",
        { class: "text" },
        h("h1", {}, campaign.title),
        h("p", { class: "by" }, face(campaign.organiser.display_name), h("span", {}, "Shared by ", ...person(campaign.organiser), h("br"), `for ${campaign.beneficiary.public_label}`)),
        statusText(campaign),
      ),
      picture(`kind-${campaign.beneficiary.kind}`, { class: "picture" }),
    ),
  );

  show(
    main,
    campaign.cancel_reason && notice(`The organiser cancelled this campaign: ${campaign.cancel_reason}`),
    moneySection(campaign, collections, expenses),
    campaign.status !== "draft" && followSection(campaign),
    h(
      "section",
      {},
      h("h2", {}, "What was promised"),
      campaign.description && h("p", { class: "lead" }, campaign.description),
      h(
        "dl",
        { class: "facts" },
        fact("Goal", tnd(campaign.goal_millimes)),
        fact("Collection", `${day(campaign.starts_on)} to ${day(campaign.ends_on)}`),
        fact("Proof promised by", day(campaign.proof_deadline)),
        fact("Where people give", campaign.donation_channel),
        campaign.association && fact("Partner association", ...person(campaign.association)),
        fact(
          "Authorisation to collect",
          AUTHORISATION[campaign.authorisation_status],
          campaign.authorisation_reference ? `, ${campaign.authorisation_reference}` : "",
          campaign.authorisation_body ? `, ${campaign.authorisation_body}` : "",
          campaign.authorisation_valid_until ? `, valid until ${day(campaign.authorisation_valid_until)}` : "",
        ),
      ),
    ),
    historySection(history),
  );
}

frame();
load().catch((error) =>
  show(
    main,
    h(
      "div",
      { class: "empty-state" },
      bubble(error.status === 404 ? "I cannot find this one." : "Something went wrong."),
      picture("zohra"),
      h("h1", {}, error.status === 404 ? "No campaign has this code" : "This page could not load"),
      h("p", {}, error.status === 404 ? "Check the code, or search the register." : error.message),
      h("a", { class: "button", href: "/#register" }, "Look up a campaign"),
    ),
  ),
);
