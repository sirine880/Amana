import { api, loggedIn, logIn } from "./api.js";
import { form, frame, h, show } from "./ui.js";

const main = document.getElementById("main");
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
  const section = h(
    "section",
    { class: "block" },
    h("h1", {}, creating ? "Create an account" : "Log in"),
    creating && h("p", { class: "quiet" }, "You can prepare drafts at once. A verifier checks your account before you publish."),
    creating ? registerForm() : loginForm(),
    h("p", {}, creating ? ["Already registered? ", h("a", { href: "#" }, "Log in")] : ["New here? ", h("a", { href: "#new" }, "Create an account")]),
  );
  section.style.maxWidth = "30rem";
  show(main, section);
}

if (loggedIn()) enter();
window.addEventListener("hashchange", render);
frame();
render();
