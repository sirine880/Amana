// Small helpers to build the page. Text is always inserted as text, never as
// HTML, so nothing typed by a user can run as code.

import { loggedIn, logOut } from "./api.js";

export function h(tag, options = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(options)) {
    if (value === false || value == null) continue;
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else element.setAttribute(name, value === true ? "" : value);
  }
  element.append(...children.flat().filter((child) => child != null && child !== false));
  return element;
}

export const show = (target, ...children) =>
  target.replaceChildren(...children.flat().filter((child) => child != null && child !== false));

export const tnd = (millimes) =>
  `${(millimes / 1000).toLocaleString("en-GB", { minimumFractionDigits: millimes % 1000 ? 3 : 0 })} TND`;

/** "12.5" → 12500. Works on the text, because 1.1 * 1000 is not exact in JavaScript. */
export function toMillimes(text) {
  const match = /^(\d+)(?:[.,](\d{1,3}))?$/.exec(text.trim().replaceAll(" ", ""));
  return match ? Number(match[1]) * 1000 + Number((match[2] || "").padEnd(3, "0")) : null;
}

export const day = (value) =>
  new Date(`${value}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export const moment = (value) =>
  new Date(value).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Tunis" });

export const words = (value) => {
  const text = value.replaceAll("_", " ");
  return text[0].toUpperCase() + text.slice(1);
};

export const STATUS_NAMES = {
  collecting: "Collecting",
  awaiting_proof: "Waiting for proof",
  overdue: "Proof overdue",
  complete: "Complete",
  cancelled: "Cancelled",
};

/** A status is written as a fact with a date, never as a judgement. */
export function statusText(campaign) {
  const facts = {
    draft: "Draft, only you can see it",
    collecting: `Collecting until ${day(campaign.ends_on)}`,
    awaiting_proof: `Proof due by ${day(campaign.proof_deadline)}`,
    overdue: campaign.totals.collected_millimes
      ? `Full proof not received by ${day(campaign.proof_deadline)}`
      : `No amount declared by ${day(campaign.proof_deadline)}`,
    complete: "Every dinar declared is proven",
    cancelled: "Cancelled, nothing left to prove",
  };
  return h("span", { class: `status ${campaign.status}` }, facts[campaign.status]);
}

export const picture = (name, options = {}) => h("img", { src: `/static/img/${name}.svg`, alt: "", ...options });

/** Something a character says. */
export const bubble = (text, options = {}) => h("p", { class: "bubble", ...options }, text);

export const voice = (name, text) => h("div", { class: "voice" }, picture(name), h("p", { class: "bubble side" }, text));

/** Only the invented people of the demo have a drawn face. Others get their initial. */
const FACES = { "Lina Demo": "lina", "Karim Demo": "karimhappy", "Association Yasmine (demo)": "yasmine", "Demo Verifier": "mourad", "Newcomer Demo": "sami" };
export const face = (name) => h("span", { class: "face", "aria-hidden": "true" }, FACES[name] ? picture(FACES[name]) : name[0]);

/** Share `count` coins between proven, spent and unexplained money. A small amount still gets a coin. */
export function shareCoins({ collected_millimes: collected, proven_millimes: proven, spent_millimes: spent }, count) {
  if (!collected) return { proven: 0, spent: 0, empty: count };
  const amounts = { proven, spent: spent - proven, empty: collected - spent };
  const result = {};
  for (const [name, amount] of Object.entries(amounts)) {
    result[name] = amount ? Math.max(1, Math.round((count * amount) / collected)) : 0;
  }
  const largest = Object.keys(result).reduce((a, b) => (result[a] >= result[b] ? a : b));
  result[largest] += count - result.proven - result.spent - result.empty;
  return result;
}

export function coins(totals, count, large = false) {
  const { collected_millimes: collected, proven_millimes: proven, spent_millimes: spent } = totals;
  return h(
    "div",
    {
      class: `coins ${large ? "large" : ""}`,
      role: "img",
      "aria-label": `${tnd(collected)} collected, ${tnd(proven)} proven, ${tnd(spent - proven)} spent without accepted proof, ${tnd(collected - spent)} not explained yet`,
    },
    Object.entries(shareCoins(totals, count)).flatMap(([name, n]) => Array.from({ length: n }, () => h("i", { class: name }))),
  );
}

export const campaignCard = (campaign, href) =>
  h(
    "article",
    { class: "card" },
    h("div", { class: `picture ${campaign.beneficiary.kind}` }, picture(`kind-${campaign.beneficiary.kind}`)),
    h(
      "div",
      { class: "text" },
      h("h3", {}, h("a", { href }, campaign.title)),
      h("p", { class: "quiet" }, `Shared by ${campaign.organiser.display_name}`),
      coins(campaign.totals, 10),
      h(
        "p",
        {},
        campaign.totals.collected_millimes
          ? `${tnd(campaign.totals.proven_millimes)} proven of ${tnd(campaign.totals.collected_millimes)}`
          : "No money declared yet",
      ),
      h("p", {}, statusText(campaign)),
    ),
  );

/** A short message at the bottom of the screen, for something that worked. */
export function toast(text) {
  document.querySelector(".toast")?.remove();
  const element = h("div", { class: "toast", role: "status" }, picture("coin-gold"), text);
  document.body.append(element);
  setTimeout(() => element.remove(), 5000);
}

/** A handful of coins, for the moments worth celebrating. */
export function celebrate(text) {
  toast(text);
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (let n = 0; n < 16; n++) {
    const coin = picture(["coin-gold", "coin-copper", "coin-silver"][n % 3], { class: "burst" });
    coin.style.setProperty("--x", `${Math.random() * 70 - 35}vw`);
    coin.style.setProperty("--y", `${-10 - Math.random() * 35}vh`);
    coin.addEventListener("animationend", () => coin.remove());
    document.body.append(coin);
  }
}

/** Let the visitor keep a file made in the browser. */
export function download(blob, name) {
  const url = URL.createObjectURL(blob);
  h("a", { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

export const notice = (message, bad = false) =>
  h("p", { class: `notice ${bad ? "bad" : ""}`, role: bad ? "alert" : "status" }, message);

/** A button that waits for its work and shows what went wrong beside it. */
export function action(label, work, options = {}) {
  const box = h("span", {});
  const button = h("button", { type: "button", ...options }, label);
  button.addEventListener("click", async () => {
    button.disabled = true;
    show(box, button);
    try {
      await work();
    } catch (error) {
      box.append(notice(error.message, true));
    }
    button.disabled = false;
  });
  box.append(button);
  return box;
}

/**
 * Build a form from a list of fields:
 * {name, label, type, help, options, value, optional, wide}
 */
export function form(fields, submitLabel, onSubmit) {
  const box = h("div", { class: "fields" });
  const message = h("div", { "aria-live": "polite" });
  const button = h("button", {}, submitLabel);

  for (const field of fields) {
    const id = `f-${field.name}-${Math.random().toString(36).slice(2, 7)}`;
    const common = { id, name: field.name, required: !field.optional, "aria-describedby": `${id}-help` };
    let input;
    if (field.options) {
      input = h("select", common, field.options.map(([value, label]) => h("option", { value }, label)));
    } else if (field.type === "textarea") {
      input = h("textarea", common);
    } else {
      input = h("input", {
        ...common,
        type: field.type === "money" ? "text" : field.type || "text",
        inputmode: field.type === "money" && "decimal",
        accept: field.type === "file" && ".pdf,.png,.jpg,.jpeg",
        autocomplete: field.autocomplete,
      });
    }
    if (field.value != null) input.value = field.value;
    const label = field.optional ? `${field.label} (optional)` : field.label;
    box.append(
      h(
        "div",
        { class: `field ${field.wide ? "wide" : ""}` },
        h("label", { for: id }, label),
        input,
        h("small", { id: `${id}-help` }, field.help || ""),
      ),
    );
  }

  const element = h("form", { novalidate: true }, box, message, button);

  const mark = (name, text) => {
    const input = element.elements[name];
    if (!input) return false;
    input.setAttribute("aria-invalid", "true");
    const help = document.getElementById(input.getAttribute("aria-describedby"));
    help.textContent = text;
    help.classList.add("error");
    return true;
  };

  element.addEventListener("submit", async (event) => {
    event.preventDefault();
    show(message);
    for (const field of fields) {
      const input = element.elements[field.name];
      input.removeAttribute("aria-invalid");
      const help = document.getElementById(input.getAttribute("aria-describedby"));
      help.textContent = field.help || "";
      help.classList.remove("error");
    }
    const values = {};
    for (const field of fields) {
      const input = element.elements[field.name];
      if (field.type === "file") values[field.name] = input.files[0] || null;
      else if (field.type === "money") values[field.name] = toMillimes(input.value);
      else if (field.type === "password") values[field.name] = input.value;
      else values[field.name] = input.value.trim() || null;
      if (values[field.name] == null && !field.optional) {
        mark(field.name, field.type === "money" ? "Write an amount such as 250 or 250.500." : "This is needed.");
      }
    }
    const wrong = element.querySelector('[aria-invalid="true"]');
    if (wrong) return wrong.focus();

    button.disabled = true;
    try {
      await onSubmit(values);
    } catch (error) {
      const unmatched = Object.entries(error.fields || {}).filter(([name, text]) => !mark(name, text));
      show(message, notice([error.message, ...unmatched.map(([, text]) => text)].join(" "), true));
      element.querySelector('[aria-invalid="true"]')?.focus();
    }
    button.disabled = false;
  });
  return element;
}

export async function frame() {
  const link = (href, label) => h("a", { href, "aria-current": location.pathname === href && "page" }, label);
  show(
    document.getElementById("top"),
    h(
      "div",
      { class: "wrap" },
      h("a", { class: "brand", href: "/" }, h("img", { src: "/static/icon.svg", alt: "" }), "Amana"),
      h(
        "nav",
        { "aria-label": "Main" },
        link("/#register", "Campaigns"),
        link("/#follow", "How it works"),
        link("/developers", "For developers"),
        loggedIn()
          ? [link("/workspace", "Workspace"), h("button", { class: "link", onclick: () => (logOut(), location.assign("/")) }, "Log out")]
          : h("a", { class: "button", href: "/account" }, "Log in"),
      ),
    ),
  );
  show(
    document.getElementById("bottom"),
    h(
      "div",
      { class: "wrap" },
      h("div", {}, h("strong", {}, "Amana means something entrusted to you."), h("p", {}, "Amana never receives or holds donations. A status describes documents and dates, not people.")),
      h("ul", {}, h("li", {}, h("a", { href: "/#register" }, "Look up a campaign")), h("li", {}, h("a", { href: "/account#new" }, "Register your appeal")), h("li", {}, h("a", { href: "/developers" }, "For developers"))),
      h("p", { class: "credits" }, "Characters made with ", h("a", { href: "https://www.openpeeps.com", rel: "noopener" }, "Open Peeps"), " by Pablo Stanley (CC0). Coins and small scenes drawn for Amana."),
    ),
  );
  const health = await fetch("/health").then((answer) => answer.json()).catch(() => ({}));
  if (health.demo) {
    document.body.prepend(h("div", { class: "demo" }, "Demo: every person, campaign and receipt here is fictional."));
  }
  return health;
}
