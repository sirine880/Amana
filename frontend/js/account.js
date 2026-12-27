import { api, loggedIn, logIn } from "./api.js";
import { bubble, face, form, frame, h, picture, show } from "./ui.js";

const main = document.getElementById("main");
let demo = false;
const enter = () => location.assign("/workspace");

const loginForm = () =>
  form(
    [
      { name: "email", label: "Email", type: "email", autocomplete: "username", wide: true },
      { name: "password", label: "Password", type: "password", autocomplete: "current-password", wide: true },
    ],
    "Log in",
    async ({ email, password }) => (await logIn(email, password), enter()),
  );

const DEMO = [
  ["lina@example.com", "Lina Demo", "Lina", "shares appeals"],
  ["karim@example.com", "Karim Demo", "Karim", "is late with proof"],
  ["association@example.com", "Association Yasmine (demo)", "Yasmine", "runs an association"],
  ["verifier@example.com", "Demo Verifier", "Mourad", "checks receipts"],
  ["newcomer@example.com", "Newcomer Demo", "Sami", "is not approved yet"],
];

/** Choosing a character fills in the address. The password still has to be known. */
function demoPeople(target) {
  const buttons = DEMO.map(([email, name, short, role]) =>
    h("button", { type: "button", "aria-pressed": false, onclick: (event) => {
      buttons.forEach((button) => button.setAttribute("aria-pressed", button === event.currentTarget));
      target.elements.email.value = email;
      target.elements.password.focus();
    } }, face(name), h("span", {}, h("b", {}, short), h("small", {}, role))),
  );
  return h("div", {}, h("p", {}, "This is a demo. Choose who you want to be, then type the demo password."), h("div", { class: "people" }, buttons));
}

const registerForm = () =>
  form(
    [
      { name: "role", label: "I am", wide: true, options: [["influencer", "A public figure who shares appeals"], ["association", "An association that receives donations"]] },
      { name: "display_name", label: "Public name", wide: true },
      { name: "public_profile_url", label: "Public profile", type: "url", optional: true, wide: true, help: "Your page or account, starting with https://. The verifier uses it to check that the account is yours." },
      { name: "email", label: "Email", type: "email", autocomplete: "username", wide: true },
      { name: "password", label: "Password", type: "password", autocomplete: "new-password", wide: true, help: "10 characters or more." },
    ],
    "Create account",
    async (values) => {
      await api.post("/users", values);
      await logIn(values.email, values.password);
      enter();
    },
  );

function render() {
  const creating = location.hash === "#new";
  document.title = `${creating ? "Create an account" : "Log in"} | Amana`;
  const entry = creating ? registerForm() : loginForm();
  show(
    main,
    h(
      "div",
      { class: "login" },
      h("div", { class: "welcome field-green" }, bubble(creating ? "Promise a date. Then keep it." : "Good to see you again!"), picture(creating ? "lina" : "sami")),
      h(
        "section",
        {},
        h("h1", {}, creating ? "Create an account" : "Log in"),
        creating ? h("p", { class: "quiet" }, "You can prepare drafts at once. A verifier checks your account before you publish.") : demo && demoPeople(entry),
        entry,
        h("p", {}, creating ? ["Already registered? ", h("a", { href: "#" }, "Log in")] : ["New here? ", h("a", { href: "#new" }, "Create an account")]),
      ),
    ),
  );
}

if (loggedIn()) enter();
window.addEventListener("hashchange", render);
frame().then((health) => {
  demo = health.demo;
  if (demo && location.hash !== "#new") render();
});
render();
