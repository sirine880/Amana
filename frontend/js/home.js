import { api } from "./api.js";
import { campaignRow, frame, h, notice, show, STATUS_NAMES, tnd } from "./ui.js";

const list = document.getElementById("list");
const summary = document.getElementById("summary");
const status = document.getElementById("status");
const search = document.getElementById("search");
let page = 1;

async function load() {
  const filters = new URLSearchParams({ page, page_size: 10 });
  if (search.q.value.trim()) filters.set("q", search.q.value.trim());
  if (status.value) filters.set("status", status.value);
  try {
    const found = await api.get(`/campaigns?${filters}`);
    show(list, found.items.map((campaign) => campaignRow(campaign, `/c/${campaign.code}`)));
    if (filters.has("q") || filters.has("status")) {
      summary.textContent = found.total
        ? `${found.total} found.`
        : "Nothing found. An appeal that is not here has not been registered; that alone says nothing about it.";
    } else {
      const totals = await api.get("/stats");
      summary.textContent = `${totals.campaigns} campaigns. ${tnd(totals.proven_millimes)} proven of ${tnd(totals.collected_millimes)} declared as collected.`;
    }
    const go = (step) => () => ((page += step), load());
    show(
      document.getElementById("pages"),
      page > 1 && h("button", { class: "plain", onclick: go(-1) }, "Previous"),
      page * found.page_size < found.total && h("button", { class: "plain", onclick: go(1) }, "Next"),
    );
  } catch (error) {
    show(list, notice(error.message, true));
  }
}

show(
  status,
  h("option", { value: "" }, "all"),
  Object.entries(STATUS_NAMES).map(([value, name]) => h("option", { value }, name.toLowerCase())),
);
const restart = () => ((page = 1), load());
status.addEventListener("change", restart);
search.addEventListener("submit", (event) => (event.preventDefault(), restart()));
frame();
load();
