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

export function moneyBar(campaign, large = false) {
  const { collected_millimes: collected, proven_millimes: proven, spent_millimes: spent } = campaign.totals;
  const part = (amount) => `${collected ? (100 * amount) / collected : 0}%`;
  const bar = h(
    "div",
    {
      class: `bar ${campaign.status} ${large ? "large" : ""}`,
      role: "img",
      "aria-label": `${tnd(collected)} collected, ${tnd(proven)} proven, ${tnd(spent - proven)} spent without accepted proof`,
    },
    h("i", { class: "proven" }),
    h("i", { class: "spent" }),
  );
  bar.children[0].style.width = part(proven);
  bar.children[1].style.width = part(spent - proven);
  return bar;
}

export const campaignRow = (campaign, href) =>
  h(
    "article",
    {},
    h("div", { class: "row-top" }, h("h3", {}, h("a", { href }, campaign.title)), statusText(campaign)),
    h("div", { class: "quiet" }, `${campaign.organiser.display_name}, for ${campaign.beneficiary.public_label}`),
    moneyBar(campaign),
    h(
      "div",
      { class: "quiet" },
      campaign.totals.collected_millimes
        ? `${tnd(campaign.totals.proven_millimes)} proven of ${tnd(campaign.totals.collected_millimes)} collected`
        : "No money declared yet",
    ),
  );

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
  show(
    document.getElementById("top"),
    h("a", { class: "brand", href: "/" }, h("img", { src: "/static/icon.svg", alt: "" }), "Amana"),
    h(
      "nav",
      { "aria-label": "Main" },
      h("a", { href: "/" }, "Register"),
      h("a", { href: "/docs" }, "API"),
      loggedIn()
        ? [
            h("a", { href: "/workspace" }, "Workspace"),
            h("button", { class: "link", onclick: () => (logOut(), location.assign("/")) }, "Log out"),
          ]
        : h("a", { href: "/account" }, "Log in"),
    ),
  );
  show(
    document.getElementById("bottom"),
    "Amana never receives or holds donations. A status describes documents and dates, not people.",
  );
  const health = await fetch("/health").then((answer) => answer.json()).catch(() => ({}));
  if (health.demo) {
    document.body.prepend(h("div", { class: "demo" }, "Demo: every person, campaign and receipt here is fictional."));
  }
}
