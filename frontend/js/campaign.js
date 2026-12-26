import { api } from "./api.js";
import { day, frame, h, moment, moneyBar, notice, show, statusText, tnd, words } from "./ui.js";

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

function receiptState(expense) {
  if (expense.voided_at) return "Cancelled by the organiser";
  const receipt = expense.receipts.at(-1);
  if (!receipt) return "No receipt yet";
  return h(
    "div",
    {},
    { pending: "Receipt waiting for a verifier", accepted: "Receipt accepted", rejected: "Receipt not accepted" }[receipt.state],
    receipt.state === "accepted" && receipt.has_public_copy &&
      [" ", h("a", { href: `/api/v1/receipts/${receipt.id}/public-file`, target: "_blank", rel: "noopener" }, "Open it")],
    receipt.review_note && h("div", { class: "reply" }, `Verifier: ${receipt.review_note}`),
    receipt.organiser_reply && h("div", { class: "reply" }, `Organiser: ${receipt.organiser_reply}`),
  );
}

function person(user) {
  const name = user.public_profile_url
    ? h("a", { href: user.public_profile_url, rel: "noopener nofollow" }, user.display_name)
    : user.display_name;
  return [name, user.approved ? "" : " (account not approved at present)"];
}

function legend({ collected_millimes, confirmed_millimes, spent_millimes, proven_millimes }, hasAssociation) {
  const item = (key, name, amount) =>
    h("div", {}, h("dt", {}, key && h("span", { class: `key ${key}` }), name), h("dd", {}, tnd(amount)));
  return h(
    "dl",
    { class: "legend" },
    item("", "Declared as collected", collected_millimes),
    hasAssociation && item("", "Confirmed by the association", confirmed_millimes),
    item("proven", "Spent and proven", proven_millimes),
    item("spent", "Spent, not proven yet", spent_millimes - proven_millimes),
    item("empty", "Not accounted for yet", collected_millimes - spent_millimes),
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
    main,
    h(
      "section",
      { class: "block" },
      h("h1", {}, campaign.title),
      h("p", { class: "quiet" }, ...person(campaign.organiser), `, for ${campaign.beneficiary.public_label}`),
      h("p", {}, statusText(campaign)),
      moneyBar(campaign, true),
      legend(campaign.totals, Boolean(campaign.association)),
      campaign.cancel_reason && notice(`The organiser cancelled this campaign: ${campaign.cancel_reason}`),
    ),
    h(
      "section",
      {},
      h("h2", {}, "Where the money went"),
      expenses.length
        ? h(
            "table",
            { class: "stack" },
            h("thead", {}, h("tr", {}, h("th", {}, "Expense"), h("th", {}, "Date"), h("th", {}, "Proof"), h("th", { class: "number" }, "Amount"))),
            h(
              "tbody",
              {},
              expenses.map((expense) =>
                h(
                  "tr",
                  { class: expense.voided_at && "voided" },
                  h("td", {}, h("span", { class: "strike" }, expense.description), h("div", { class: "quiet" }, expense.vendor)),
                  h("td", { class: "date" }, day(expense.spent_on)),
                  h("td", {}, receiptState(expense)),
                  h("td", { class: "number strike" }, tnd(expense.amount_millimes)),
                ),
              ),
            ),
          )
        : h("p", { class: "quiet" }, "No expense declared yet."),
    ),
    h(
      "section",
      {},
      h("h2", {}, "Where the money came from"),
      collections.length
        ? h(
            "table",
            { class: "stack" },
            h("thead", {}, h("tr", {}, h("th", {}, "Date"), h("th", {}, "Channel"), h("th", {}, "Confirmation"), h("th", { class: "number" }, "Amount"))),
            h(
              "tbody",
              {},
              collections.map((line) =>
                h(
                  "tr",
                  { class: line.voided_at && "voided" },
                  h("td", {}, day(line.collected_on)),
                  h("td", {}, words(line.channel)),
                  h("td", {}, line.voided_at ? "Cancelled by the organiser" : line.confirmed_at ? "Received, says the association" : "Organiser's statement only"),
                  h("td", { class: "number strike" }, tnd(line.amount_millimes)),
                ),
              ),
            ),
          )
        : h("p", { class: "quiet" }, "No amount declared yet."),
    ),
    h(
      "section",
      {},
      h("h2", {}, "The promise"),
      campaign.description && h("p", {}, campaign.description),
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
    campaign.status !== "draft" &&
      h(
        "section",
        { class: "share" },
        h("img", { src: `/api/v1${path}/qr`, alt: "QR code that opens this page" }),
        h("div", {}, h("h2", {}, "Follow this campaign"), h("p", {}, "Scan the code, or keep this address:"), h("a", { href: `/c/${campaign.code}` }, `${location.host}/c/${campaign.code}`)),
      ),
    h(
      "section",
      {},
      h("h2", {}, "History"),
      h(
        "p",
        { class: "quiet" },
        history.intact
          ? "Every line is linked to the one before it, and the links are intact."
          : "The links between these lines are broken. An entry was altered after it was written.",
      ),
      h(
        "ol",
        { class: "history" },
        history.entries.map((entry) =>
          h(
            "li",
            {},
            h("time", { class: "quiet", datetime: entry.at }, moment(entry.at)),
            h("div", {}, HISTORY[entry.action]?.(entry.details) ?? words(entry.action), " ", h("span", { class: "quiet" }, `(${PEOPLE[entry.actor_role]})`), h("div", {}, h("code", { title: entry.hash }, entry.hash.slice(0, 16)))),
          ),
        ),
      ),
    ),
  );
}

frame();
load().catch((error) =>
  show(
    main,
    h("section", { class: "block" }, h("h1", {}, error.status === 404 ? "No campaign has this code" : "This page could not load"), h("p", {}, error.status === 404 ? "Check the code, or search the register." : error.message), h("a", { class: "button", href: "/" }, "Open the register")),
  ),
);
