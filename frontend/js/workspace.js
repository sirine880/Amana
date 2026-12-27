// The logged-in area. The part after # chooses the screen.

import { api, loggedIn } from "./api.js";
import { action, bubble, campaignCard, celebrate, coins, day, face, form, frame, h, notice, picture, show, statusText, tnd, toast, words } from "./ui.js";

const main = document.getElementById("main");
let me;

const CHANNELS = ["bank_transfer", "postal_transfer", "cheque", "cash", "mobile_payment", "platform"];
const CATEGORIES = ["goods", "medical", "transport", "fees", "transfer_to_cause", "refund", "other"];
const KINDS = ["association", "hospital", "school", "person", "other"];
const choices = (values) => values.map((value) => [value, words(value)]);
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Africa/Tunis" });

const section = (title, ...content) => h("section", {}, title && h("h2", {}, title), ...content);

function tabs(items) {
  const here = location.hash || "#";
  return h("nav", { class: "tabs", "aria-label": "Workspace" }, items.map(([href, label]) => h("a", { href, "aria-current": here === href && "page" }, label)));
}

// --- Organiser and association --------------------------------------------------

const memberTabs = () =>
  tabs([["#", "My campaigns"], ...(me.role === "influencer" ? [["#new", "New campaign"], ["#beneficiaries", "Beneficiaries"]] : [])]);

async function campaigns() {
  const found = await api.get("/campaigns?mine=true&page_size=100");
  show(
    main,
    h("h1", { class: "by" }, face(me.display_name), `Hello, ${me.display_name}`),
    memberTabs(),
    !me.approved && notice("A verifier still has to approve your account. Until then you can prepare drafts, but not publish or confirm."),
    found.items.length
      ? h("div", { class: "cards" }, found.items.map((campaign) => campaignCard(campaign, `#c/${campaign.code}`)))
      : me.role === "influencer"
        ? h("div", { class: "empty-state" }, bubble("Nothing here yet. Shall we begin?"), picture("lina"), h("p", {}, "First say who the money is for, then write the promise."), h("a", { class: "button", href: "#beneficiaries" }, "Start with the beneficiary"))
        : h("div", { class: "empty-state" }, picture("bike"), h("p", {}, "No campaign names your association as its partner yet.")),
  );
}

const beneficiaryFields = (value = {}) => [
  { name: "kind", label: "Who is it?", options: choices(KINDS), value: value.kind || "association" },
  { name: "public_label", label: "Public description", value: value.public_label, help: "For a person, never a name or an illness. Example: “A family after a house fire”." },
  { name: "consent_reference", label: "Where the written consent is kept", value: value.consent_reference, optional: true, wide: true, help: "Private. Needed for a person; for a child, also the guardian's consent and the family judge's authorisation." },
];

async function beneficiaries() {
  const list = await api.get("/beneficiaries");
  const editor = h("div", {});
  const edit = (item) => {
    show(
      editor,
      section(
        item ? "Change this beneficiary" : "Add a beneficiary",
        form(beneficiaryFields(item), "Save", async (values) => {
          await (item ? api.put(`/beneficiaries/${item.id}`, values) : api.post("/beneficiaries", values));
          await beneficiaries();
        }),
      ),
    );
  };
  edit();
  show(
    main,
    h("h1", {}, "Beneficiaries"),
    memberTabs(),
    h(
      "div",
      { class: "rows" },
      list.map((item) =>
        h(
          "div",
          { class: "row-top" },
          h("div", {}, h("h3", {}, item.public_label), h("span", { class: "quiet" }, words(item.kind))),
          h("div", { class: "buttons" }, h("button", { class: "plain", onclick: () => (edit(item), editor.scrollIntoView()) }, "Change"), action("Delete", async () => (await api.delete(`/beneficiaries/${item.id}`), beneficiaries()), { class: "plain" })),
        ),
      ),
    ),
    editor,
  );
}

async function campaignForm(campaign) {
  const [mine, partners] = await Promise.all([api.get("/beneficiaries"), api.get("/associations")]);
  const value = campaign || { starts_on: today(), authorisation_status: "not_provided" };
  if (!mine.length) {
    return h("p", {}, "First say who the money is for: ", h("a", { href: "#beneficiaries" }, "add a beneficiary"), ".");
  }
  return form(
    [
      { name: "title", label: "Title", value: value.title, wide: true },
      { name: "description", label: "What the money will pay for", type: "textarea", value: value.description, optional: true, wide: true },
      { name: "beneficiary_id", label: "For", options: mine.map((b) => [b.id, b.public_label]), value: value.beneficiary_id },
      { name: "association_id", label: "Partner association", optional: true, options: [["", "None"], ...partners.map((p) => [p.id, p.display_name])], value: value.association?.id ?? "", help: "It can confirm the money it receives." },
      { name: "goal_millimes", label: "Goal in TND", type: "money", value: value.goal_millimes && value.goal_millimes / 1000 },
      { name: "donation_channel", label: "Where people give", value: value.donation_channel, help: "Example: bank transfer to the association." },
      { name: "starts_on", label: "Collection starts", type: "date", value: value.starts_on },
      { name: "ends_on", label: "Collection ends", type: "date", value: value.ends_on },
      { name: "proof_deadline", label: "You will prove everything by", type: "date", value: value.proof_deadline, help: "Locked after publication, like the goal, dates and beneficiary." },
      { name: "authorisation_status", label: "Authorisation to collect", options: [["not_provided", "Not provided"], ["authorised", "Own permit"], ["licensed_platform", "Licensed platform"]], value: value.authorisation_status },
      { name: "authorisation_reference", label: "Permit or platform reference", optional: true, value: value.authorisation_reference },
      { name: "authorisation_body", label: "Issued by", optional: true, value: value.authorisation_body },
      { name: "authorisation_valid_until", label: "Valid until", type: "date", optional: true, value: value.authorisation_valid_until },
    ],
    campaign ? "Save" : "Save draft",
    async (values) => {
      values.beneficiary_id = Number(values.beneficiary_id);
      values.association_id = values.association_id ? Number(values.association_id) : null;
      values.description ??= "";
      const saved = await (campaign ? api.put(`/campaigns/${campaign.code}`, values) : api.post("/campaigns", values));
      if (location.hash === `#c/${saved.code}`) await manage(saved.code);
      else location.hash = `c/${saved.code}`;
    },
  );
}

async function newCampaign() {
  const editor = await campaignForm();
  show(main, h("h1", {}, "New campaign"), memberTabs(), editor);
}

const foldable = (label, content) => h("details", {}, h("summary", {}, label), content);

function collectionList(campaign, collections, reload) {
  return h(
    "div",
    { class: "rows" },
    collections.map((line) =>
      h(
        "div",
        { class: "row-top" },
        h("div", {}, h("h3", {}, tnd(line.amount_millimes)), h("span", { class: "quiet" }, `${day(line.collected_on)}, ${words(line.channel).toLowerCase()}`)),
        h(
          "div",
          { class: "buttons" },
          line.voided_at ? "Cancelled" : line.confirmed_at ? "Confirmed by the association" : "Not confirmed",
          !line.voided_at && !line.confirmed_at && me.role === "association" &&
            action("We received this", async () => (await api.put(`/collections/${line.id}/confirmation`), toast("Confirmed. Donors can see it now."), reload())),
          !line.voided_at && !line.confirmed_at && me.role === "influencer" &&
            action("Cancel this line", async () => (await api.delete(`/collections/${line.id}`), reload()), { class: "plain" }),
        ),
      ),
    ),
  );
}

function expenseFields(value = {}) {
  return [
    { name: "description", label: "What was bought", value: value.description },
    { name: "vendor", label: "Vendor", value: value.vendor },
    { name: "amount_millimes", label: "Amount in TND", type: "money", value: value.amount_millimes && value.amount_millimes / 1000 },
    { name: "spent_on", label: "Date on the receipt", type: "date", value: value.spent_on || today() },
    { name: "category", label: "Kind of expense", options: choices(CATEGORIES), value: value.category || "goods" },
    { name: "payment_method", label: "Paid by", options: choices(CHANNELS), value: value.payment_method || "bank_transfer" },
  ];
}

async function expenseItem(expense, reload) {
  const last = expense.receipts.at(-1);
  // The public list leaves out the automatic flags; members may see them.
  const detail = last && (await api.get(`/receipts/${last.id}`));
  const needsReceipt = !expense.voided_at && (!last || last.state === "rejected");
  const flags = detail?.check?.flags || [];
  return h(
    "article",
    {},
    h("div", { class: "row-top" }, h("h3", {}, `${expense.description}, ${tnd(expense.amount_millimes)}`), h("span", {}, expense.voided_at ? "Cancelled" : last ? { pending: "Waiting for a verifier", accepted: "Proven", rejected: "Receipt not accepted" }[last.state] : "Needs a receipt")),
    h("div", { class: "quiet" }, `${expense.vendor}, ${day(expense.spent_on)}`),
    last?.review_note && h("p", {}, `Verifier: ${last.review_note}`),
    last?.state === "pending" && flags.length > 0 && [h("p", {}, "The automatic check noticed:"), h("ul", { class: "flags" }, flags.map((flag) => h("li", {}, flag.message)))],
    last?.organiser_reply && h("p", {}, `Your reply: ${last.organiser_reply}`),
    !expense.voided_at && last && last.state !== "accepted" && (flags.length > 0 || last.state === "rejected") &&
      foldable("Reply publicly", form([{ name: "reply", label: "Your reply", type: "textarea", wide: true, value: last.organiser_reply }], "Send reply", async (values) => (await api.put(`/receipts/${last.id}/reply`, values), reload()))),
    needsReceipt &&
      foldable(
        last ? "Send a new receipt" : "Send the receipt",
        form(
          [
            { name: "file", label: "Receipt", type: "file", help: "PDF, PNG or JPEG, 2 MB at most. Only the verifier, the checking agent and your partner see it." },
            { name: "public_file", label: "Copy for the public", type: "file", optional: true, help: "Hide names, addresses and phone numbers first. It is shown once the receipt is accepted." },
          ],
          "Send",
          async ({ file, public_file }) => {
            const body = new FormData();
            body.append("file", file);
            if (public_file) body.append("public_file", public_file);
            await api.post(`/expenses/${expense.id}/receipts`, body);
            toast("Receipt sent. A verifier will read it.");
            await reload();
          },
        ),
      ),
    needsReceipt &&
      foldable("Correct or cancel this expense", h("div", {}, form(expenseFields(expense), "Save correction", async (values) => (await api.put(`/expenses/${expense.id}`, values), reload())), h("div", { class: "buttons" }, action("Cancel this expense", async () => (await api.delete(`/expenses/${expense.id}`), reload()), { class: "plain" })))),
  );
}

/** The one thing to do now, said by a character. */
function nextStep(campaign, collections, expenses) {
  const owner = campaign.organiser.id === me.id;
  const { collected_millimes: collected, spent_millimes: spent } = campaign.totals;
  const live = expenses.filter((expense) => !expense.voided_at);
  const last = (expense) => expense.receipts.at(-1)?.state;
  const missing = live.filter((expense) => !last(expense) || last(expense) === "rejected");
  const waiting = live.filter((expense) => last(expense) === "pending");
  const unconfirmed = collections.filter((line) => !line.voided_at && !line.confirmed_at);
  const say = (who, title, text) => h("div", { class: "next" }, picture(who), h("div", {}, h("h2", {}, title), h("p", {}, text)));

  if (campaign.status === "draft") return say("lina", "Read it once more, then publish", "Publishing is final: the goal, dates, beneficiary and donation channel are then locked, and the campaign can no longer be deleted.");
  if (campaign.status === "complete") return say("karimhappy", "All done!", "Every dinar has a receipt that was accepted. Share the public page, your donors will like it.");
  if (!owner) {
    return unconfirmed.length
      ? say("yasmine", "Did this money reach you?", `${unconfirmed.length} amount${unconfirmed.length > 1 ? "s" : ""} to compare with your bank statement.`)
      : say("yasmine", "Nothing to confirm", "You have confirmed every amount declared so far.");
  }
  if (!collected) return say("lina", "Say how much came in", "Declare each amount when it arrives. You can write 0 if nobody gave.");
  if (missing.length) return say("karim", missing.length > 1 ? `${missing.length} purchases need a receipt` : "One purchase needs a receipt", `Start with “${missing[0].description}”. A clear photo is enough.`);
  if (collected > spent) return say("lina", `${tnd(collected - spent)} still to explain`, "Add each purchase as you make it, while the receipt is still in your pocket.");
  return say("mourad", "Now it is my turn", `${waiting.length} receipt${waiting.length > 1 ? "s are" : " is"} waiting for a verifier. You have nothing to do.`);
}

async function manage(code) {
  const reload = () => manage(code);
  const path = `/campaigns/${code}`;
  const [campaign, collections, expenses] = await Promise.all([api.get(path), api.get(`${path}/collections`), api.get(`${path}/expenses`)]);
  const owner = campaign.organiser.id === me.id;
  const items = await Promise.all(expenses.map((expense) => expenseItem(expense, reload)));
  const top = [h("h1", {}, campaign.title), memberTabs(), h("p", {}, statusText(campaign)), nextStep(campaign, collections, expenses)];

  if (campaign.status === "draft") {
    const editor = owner && (await campaignForm(campaign));
    show(
      main,
      top,
      owner &&
        h(
          "div",
          { class: "buttons" },
          action("Publish", async () => (await api.put(`${path}/publication`), celebrate("Published. Your promise is public now."), reload())),
          action("Delete draft", async () => (await api.delete(path), (location.hash = "")), { class: "plain" }),
        ),
      editor,
    );
    return;
  }

  const left = campaign.totals.collected_millimes - campaign.totals.spent_millimes;
  show(
    main,
    top,
    coins(campaign.totals, 40, true),
    h("p", {}, `${tnd(campaign.totals.collected_millimes)} collected, ${tnd(campaign.totals.proven_millimes)} proven, ${tnd(left)} left to declare.`),
    h("div", { class: "buttons" }, h("a", { class: "button plain", href: `/c/${code}` }, "Public page"), h("a", { class: "button plain", href: `/api/v1${path}/qr`, download: `amana-${code}.svg` }, "Download QR code")),
    section(
      "Money collected",
      collectionList(campaign, collections, reload),
      owner &&
        foldable(
          "Declare money collected",
          form(
            [
              { name: "amount_millimes", label: "Amount in TND", type: "money", help: "Write 0 if nothing came in." },
              { name: "collected_on", label: "Date", type: "date", value: today() },
              { name: "channel", label: "How it was given", options: choices(CHANNELS) },
              { name: "note", label: "Public note", optional: true },
            ],
            "Declare",
            async (values) => (await api.post(`${path}/collections`, values), reload()),
          ),
        ),
    ),
    section(
      "Money spent",
      h("div", { class: "rows" }, items),
      left > 0 && foldable("Declare an expense", form(expenseFields(), "Declare", async (values) => (await api.post(`${path}/expenses`, values), reload()))),
    ),
    owner && !campaign.cancel_reason &&
      section(
        "Cancel the campaign",
        h("p", { class: "quiet" }, "The page stays public. Money already collected must still be spent, refunded or passed to another cause, with proof."),
        foldable("Cancel this campaign", form([{ name: "reason", label: "Public reason", type: "textarea", wide: true }], "Cancel the campaign", async (values) => (await api.put(`${path}/cancellation`, values), reload()))),
      ),
  );
}

// --- Verifier -------------------------------------------------------------------

const verifierTabs = () => tabs([["#", "Receipts"], ["#accounts", "Accounts"]]);

function checkResult(check) {
  if (!check || check.state === "queued") return h("p", { class: "quiet" }, "The automatic check has not run yet.");
  if (check.result === "match") return h("p", {}, "The automatic check found no difference. Look at the receipt yourself before you decide.");
  return [
    h("p", {}, check.result === "unreadable" ? "The automatic check could not read the total." : "The automatic check noticed:"),
    check.flags.length > 0 && h("ul", { class: "flags" }, check.flags.map((flag) => h("li", {}, flag.message))),
    check.agent_note && h("p", { class: "quiet" }, `Agent's note: ${check.agent_note}`),
  ];
}

async function reviewItem(receipt) {
  const url = await api.file(`/receipts/${receipt.id}/file`);
  const preview = receipt.file_type === "application/pdf"
    ? h("iframe", { class: "preview", src: `${url}#toolbar=0&navpanes=0&view=FitH`, title: "Receipt" })
    : h("img", { class: "preview", src: url, alt: "Receipt" });
  const { expense, campaign } = receipt;
  return h(
    "article",
    { class: "review" },
    h("div", {}, preview, h("a", { href: url, target: "_blank" }, "Open the receipt")),
    h(
      "div",
      {},
      h("h2", {}, tnd(expense.amount_millimes)),
      h("p", {}, `${expense.description}, ${expense.vendor}, ${day(expense.spent_on)}, paid by ${words(expense.payment_method).toLowerCase()}`),
      h("p", { class: "quiet" }, h("a", { href: `/c/${campaign.code}` }, campaign.title), `, ${campaign.organiser.display_name}`),
      checkResult(receipt.check),
      receipt.organiser_reply && h("p", {}, `Organiser's reply: ${receipt.organiser_reply}`),
      form(
        [
          { name: "decision", label: "Your decision", wide: true, options: [["", "Choose"], ["accepted", "Accept: it proves the full amount"], ["rejected", "Do not accept"]] },
          { name: "note", label: "Public note", type: "textarea", optional: true, wide: true, help: "Needed when you do not accept. State what is missing, without judging the person." },
        ],
        "Record decision",
        async (values) => {
          await api.put(`/receipts/${receipt.id}/review`, values);
          if (values.decision === "accepted") celebrate(`${tnd(expense.amount_millimes)} proven.`);
          else toast("Recorded. The organiser can read your reason.");
          await receipts();
        },
      ),
    ),
  );
}

async function receipts() {
  const waiting = await api.get("/receipts?state=pending");
  const items = await Promise.all(waiting.map(reviewItem));
  show(main, h("h1", {}, "Receipts to review"), verifierTabs(), items.length ? h("div", { class: "rows" }, items) : h("div", { class: "empty-state" }, bubble("No papers left. Time for a coffee."), picture("mourad")));
}

async function accounts() {
  const list = await api.get("/users");
  show(
    main,
    h("h1", {}, "Accounts"),
    verifierTabs(),
    h("p", { class: "quiet" }, "Approve an account once you have checked that it belongs to the person or association it names."),
    h(
      "div",
      { class: "rows" },
      list.map((user) => {
        const path = `/users/${user.id}/approval`;
        return h(
          "div",
          { class: "row-top" },
          h("div", { class: "by" }, face(user.display_name), h("div", {}, h("h3", {}, user.display_name), h("span", { class: "quiet" }, `${words(user.role)}, ${user.email} `), user.public_profile_url && h("a", { href: user.public_profile_url, rel: "noopener nofollow", target: "_blank" }, "Profile"))),
          user.approved
            ? action("Withdraw approval", async () => (await api.delete(path), accounts()), { class: "plain" })
            : action("Approve", async () => (await api.put(path), accounts())),
        );
      }),
    ),
  );
}

// --- Choose the screen ----------------------------------------------------------

async function route() {
  const [screen, code] = location.hash.slice(1).split("/");
  const screens = me.role === "verifier"
    ? { "": receipts, accounts }
    : { "": campaigns, new: newCampaign, beneficiaries, c: () => manage(code) };
  try {
    await (screens[screen] || screens[""])();
    window.scrollTo(0, 0);
  } catch (error) {
    if (!loggedIn()) return location.assign("/account");
    show(main, h("h1", {}, "This screen could not load"), notice(error.message, true), h("a", { href: "/workspace" }, "Back to the workspace"));
  }
}

async function start() {
  if (!loggedIn()) return location.assign("/account");
  frame();
  try {
    me = await api.get("/users/me");
  } catch (error) {
    if (!loggedIn()) return location.assign("/account");
    return show(main, notice(error.message, true));
  }
  window.addEventListener("hashchange", route);
  await route();
}

start();
