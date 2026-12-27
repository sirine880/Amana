import { frame, h, show, tnd } from "./ui.js";

const list = (names) => names.join(", ");
const QUESTIONS = [
  { ask: "How much is proven, over all campaigns?", path: "/stats", say: (a) => `${tnd(a.proven_millimes)} proven of ${tnd(a.collected_millimes)} collected, in ${a.campaigns} campaigns.` },
  { ask: "Which campaigns are late with their proof?", path: "/campaigns?status=overdue", say: (a) => (a.total ? list(a.items.map((c) => c.title)) : "None today.") },
  { ask: "What did the children’s ward money buy?", path: "/campaigns/HSPTAX37/expenses", say: (a) => list(a.map((e) => `${e.description} (${tnd(e.amount_millimes)})`)) },
  { ask: "Has anyone altered the history?", path: "/campaigns/HSPTAX37/history", say: (a) => (a.intact ? `No. All ${a.entries.length} lines are still linked.` : "Yes. The links are broken.") },
  { ask: "What happens if I ask for private data?", path: "/users/me", say: (a) => `The door stays closed: “${a.message}”` },
];

const buttons = QUESTIONS.map((question) => h("button", { type: "button", "aria-pressed": false, onclick: () => ask(question) }, question.ask));
const answer = h("div", { class: "answer", "aria-live": "polite" });
let last; // a slow answer must not replace a newer one

async function ask(question) {
  last = question;
  buttons.forEach((button, n) => button.setAttribute("aria-pressed", QUESTIONS[n] === question));
  const url = `/api/v1${question.path}`;
  const request = h("p", {}, h("code", {}, "GET ", h("a", { href: url }, url)));
  show(answer, request, "Asking…");
  try {
    const reply = await fetch(url);
    const body = await reply.json();
    if (last !== question) return;
    show(answer, request, h("p", { class: "said" }, question.say(body)), h("p", {}, `Status ${reply.status}. This is what the program receives:`), h("pre", { tabindex: "0", "aria-label": "Answer in JSON" }, JSON.stringify(body, null, 2)));
  } catch {
    if (last === question) show(answer, request, "The server did not answer. Try again in a moment.");
  }
}

show(document.getElementById("try"), h("div", { class: "ask" }, buttons), answer);
document.getElementById("s1").textContent = `curl -X POST ${location.origin}/api/v1/oauth/token \\\n  -d grant_type=password \\\n  -d username=lina@example.com \\\n  -d password=THE_DEMO_PASSWORD`;
document.getElementById("s2").textContent = `curl -X POST ${location.origin}/api/v1/beneficiaries \\\n  -H "Authorization: Bearer THE_TOKEN" \\\n  -H "Content-Type: application/json" \\\n  -d '{"kind": "school", "public_label": "A village school"}'`;
frame();
ask(QUESTIONS[0]);
