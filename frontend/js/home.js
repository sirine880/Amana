import { api } from "./api.js";
import { bubble, campaignCard, coins, frame, h, notice, picture, show, STATUS_NAMES, tnd, voice } from "./ui.js";

const $ = (id) => document.getElementById(id);

// --- The coins of the first picture ----------------------------------------------

for (const button of document.querySelectorAll(".toss")) {
  button.addEventListener("click", () => {
    button.classList.remove("flip");
    void button.offsetWidth; // lets the animation start again
    button.classList.add("flip");
  });
}

// --- Follow 100 dinars -----------------------------------------------------------

const split = (collected, spent, proven) => ({ collected_millimes: collected * 1000, spent_millimes: spent * 1000, proven_millimes: proven * 1000 });
const STEPS = [
  { name: "Promise", who: "lina", says: "3,000 dinars, for heaters in a school. Proof by the 15th.", title: "First, a promise with a date", text: "Before asking, Lina writes the goal, who it is for and the day she will have proved everything. Once it is published she cannot change them.", money: split(0, 0, 0), caption: "Nothing collected yet" },
  { name: "Collected", who: "yasmine", says: "We received it. All of it.", title: "Your 100 dinars arrive", text: "They go to the association’s account, never to Amana. Lina declares the amount, and Yasmine, who runs the association, confirms that it really came in.", money: split(100, 0, 0), caption: "100 TND collected, none explained" },
  { name: "Spent", who: "lina", says: "Four heaters. Here is the bill.", title: "Every purchase gets its own line", text: "What was bought, where, when and for how much, with the receipt attached. Until someone has checked the receipt, the coins stay striped.", money: split(100, 100, 0), caption: "100 TND spent, waiting for a check" },
  { name: "Proven", who: "mourad", says: "The paper says the same. Accepted!", title: "A person looks at the paper", text: "A program compares the receipt with the line. Then Mourad, a verifier, reads it and decides. Only now do the coins turn gold.", money: split(100, 100, 100), caption: "100 TND proven" },
];
const LATE = { who: "karim", says: "I still owe you some receipts…", title: "And if the proof never comes?", text: "The page says so, with the date: “Full proof not received by 12 December.” No insult and no accusation. Karim can reply there, and send the missing receipts at any time.", money: split(100, 70, 40), caption: "40 TND proven, 30 spent without proof, 30 unexplained" };

function walk() {
  const fingers = picture("fingers", { class: "fingers" });
  const names = STEPS.map((step) => h("li", {}, step.name));
  const stage = h(
    "div",
    {},
    STEPS.map((step, n) => h("button", { type: "button", "aria-label": `Step ${n + 1}: ${step.name}`, onclick: () => go(n) }, picture(`stack-${2 * n + 2}`))),
    fingers,
  );
  const text = h("div", { class: "step", "aria-live": "polite" });
  function go(n) {
    const step = STEPS[n] || LATE;
    fingers.style.setProperty("--step", Math.min(n, 3));
    names.forEach((name, i) => name.classList.toggle("now", i === n));
    show(
      text,
      voice(step.who, step.says),
      h("h3", {}, step.title),
      h("p", {}, step.text),
      coins(step.money, 10),
      h("p", { class: "quiet" }, step.caption),
      h(
        "div",
        { class: "buttons" },
        n < 3 && h("button", { type: "button", onclick: () => go(n + 1) }, "Next step"),
        n === 3 && h("button", { type: "button", onclick: () => go(4) }, "What if the proof never comes?"),
        n > 0 && h("button", { type: "button", class: "plain", onclick: () => go(n === 4 ? 0 : n - 1) }, n === 4 ? "Start again" : "Back"),
      ),
    );
  }
  show($("walk"), h("div", { class: "stage" }, stage, h("ol", { "aria-hidden": "true" }, names)), text);
  go(0);
}

// --- Would you accept this receipt? ----------------------------------------------

const ROUNDS = [
  { item: "Four electric heaters", said: ["Atlas Equipment Demo", "3 Nov 2026", "2,400 TND"], paper: ["Atlas Equipment Demo", "3 Nov 2026", "2,400 TND"], differs: null, why: "Same shop, same day, same total. I would accept it too." },
  { item: "Second monitor", said: ["Medix Supplies Demo", "18 Nov 2026", "4,200 TND"], paper: ["Medix Supplies Demo", "18 Nov 2026", "3,700 TND"], differs: 2, why: "500 dinars are missing. It may be a typing mistake, so I ask before I decide." },
  { item: "Delivery to the ward", said: ["Carthage Transport Demo", "19 Nov 2026", "650 TND"], paper: ["Carthage Transport Demo", "19 Aug 2026", "650 TND"], differs: 1, why: "The paper is from August. The campaign only began in October." },
];
let caught = 0;

function slip(title, kind, [shop, date, total], differs) {
  const line = (name, value, n) => h("div", { class: `${n === 2 ? "total" : ""} ${differs === n ? "differs" : ""}` }, h("dt", {}, name), h("dd", {}, value));
  return h("div", { class: `slip ${kind}` }, h("h3", {}, title), h("dl", {}, line("Shop", shop, 0), line("Date", date, 1), line("Total", total, 2)));
}

function play(n) {
  const round = ROUNDS[n];
  if (!round) {
    const again = () => ((caught = 0), play(0));
    show(
      $("game"),
      h(
        "div",
        { class: "judge", style: "grid-column: 1 / -1" },
        bubble(caught === ROUNDS.length ? "Three out of three. Do you want my job?" : `${caught} out of ${ROUNDS.length}. That is why nobody checks alone.`),
        picture("mourad"),
        h("p", { class: "lead" }, "On Amana a program makes this first comparison. Then a person reads the paper and decides."),
        h("div", { class: "buttons" }, h("button", { type: "button", onclick: again }, "Play again"), h("a", { class: "button plain", href: "/c/HSPTAX37" }, "See this case in the register")),
      ),
    );
    return;
  }
  const judge = h("div", { class: "judge", "aria-live": "polite" });
  const answer = (accepts) => {
    const right = accepts === (round.differs === null);
    caught += right;
    render(round.differs);
    show(
      judge,
      bubble(`${right ? "Yes!" : "Look again."} ${round.why}`),
      picture("mourad"),
      h("div", { class: "buttons" }, h("button", { type: "button", onclick: () => play(n + 1) }, n + 1 < ROUNDS.length ? "Next receipt" : "See my result")),
    );
    judge.querySelector("button").focus({ preventScroll: true });
  };
  const render = (differs) => show($("game"), slip(round.item, "said", round.said, differs), slip("RECEIPT", "paper", round.paper, differs), judge);
  show(
    judge,
    bubble(`Receipt ${n + 1} of ${ROUNDS.length}. What do you think?`),
    picture("mourad"),
    h(
      "div",
      { class: "buttons" },
      h("button", { type: "button", class: "sun", onclick: () => answer(true) }, "It matches"),
      h("button", { type: "button", onclick: () => answer(false) }, "Something is off"),
    ),
  );
  render(null);
}

// --- Which one are you? ----------------------------------------------------------

const PEOPLE = [
  { tab: "I gave money", who: "zohra", name: "Zohra gave 50 dinars at the post office", steps: ["She types the influencer’s name, or scans the code under the video.", "She sees gold coins for what is proven and empty ones for what is not explained.", "She puts the promised date in her calendar and looks again that day."], go: ["#register", "Look up a campaign"] },
  { tab: "I share appeals", who: "lina", name: "Lina has a large audience and a good name to keep", steps: ["She registers the appeal and promises a date before she posts the video.", "She adds each purchase with its receipt, from her phone.", "She posts the story image: people see the result, and trust the next appeal."], go: ["/account#new", "Register an appeal"] },
  { tab: "I run an association", who: "yasmine", name: "Yasmine receives money collected by someone else", steps: ["The organiser names her association as the partner.", "She confirms the amounts that really reached the account.", "Her donors see the same number on both sides."], go: ["/account#new", "Create an account"] },
  { tab: "I check receipts", who: "mourad", name: "Mourad reads the papers before they count", steps: ["The checking program has already compared the total, date and shop.", "He opens the receipt, reads it himself and decides.", "When he says no he writes the reason, and everybody can read it."], go: ["#check", "Try his job"] },
];

function people() {
  const tabs = PEOPLE.map((person, n) => h("button", { type: "button", role: "tab", id: `tab-${n}`, "aria-controls": "panel", onclick: () => choose(n) }, person.tab));
  function choose(n, focus) {
    const { who, name, steps, go } = PEOPLE[n];
    tabs.forEach((tab, i) => (tab.setAttribute("aria-selected", i === n), (tab.tabIndex = i === n ? 0 : -1)));
    if (focus) tabs[n].focus();
    $("panel").setAttribute("aria-labelledby", `tab-${n}`);
    show($("panel"), h("div", { class: "capsule" }, picture(who)), h("div", {}, h("h3", { style: "font-size: 1.7rem" }, name), h("ol", {}, steps.map((step) => h("li", {}, h("span", {}, step)))), h("a", { class: "button", href: go[0] }, go[1])));
  }
  $("tabs").addEventListener("keydown", (event) => {
    const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (move) choose((tabs.indexOf(document.activeElement) + move + tabs.length) % tabs.length, true);
  });
  show($("tabs"), tabs);
  choose(0);
}

// --- The register ----------------------------------------------------------------

let page = 1;
let status = "";

async function load() {
  const filters = new URLSearchParams({ page, page_size: 10 });
  const text = $("search").q.value.trim();
  if (text) filters.set("q", text);
  if (status) filters.set("status", status);
  for (const chip of $("filters").children) chip.setAttribute("aria-pressed", chip.value === status);
  try {
    const found = await api.get(`/campaigns?${filters}`);
    show(
      $("list"),
      found.items.length
        ? found.items.map((campaign) => campaignCard(campaign, `/c/${campaign.code}`))
        : h("div", { class: "empty-state", style: "grid-column: 1 / -1" }, bubble("I looked everywhere."), picture("zohra"), h("p", {}, "An appeal that is not here has not been registered. That alone says nothing about it.")),
    );
    if (text || status) {
      $("summary").textContent = found.total ? `${found.total} found.` : "Nothing found.";
    } else {
      const totals = await api.get("/stats");
      $("summary").textContent = `${totals.campaigns} campaigns. ${tnd(totals.proven_millimes)} proven of ${tnd(totals.collected_millimes)} collected.`;
    }
    const go = (step) => () => ((page += step), load());
    show(
      $("pages"),
      page > 1 && h("button", { class: "plain", onclick: go(-1) }, "Previous"),
      page * found.page_size < found.total && h("button", { class: "plain", onclick: go(1) }, "Next"),
    );
  } catch (error) {
    show($("list"), notice(error.message, true));
  }
}

const restart = () => ((page = 1), load());
show(
  $("filters"),
  [["", "All"], ...Object.entries(STATUS_NAMES)].map(([value, name]) => h("button", { type: "button", value, onclick: () => ((status = value), restart()) }, name)),
);
$("search").addEventListener("submit", (event) => (event.preventDefault(), restart()));
let typing;
$("q").addEventListener("input", () => (clearTimeout(typing), (typing = setTimeout(restart, 350))));

frame();
walk();
play(0);
people();
load().then(() => location.hash.length > 1 && document.getElementById(location.hash.slice(1))?.scrollIntoView());
