// Every call to the API goes through this file.

const ROOT = "/api/v1";
const store = window.sessionStorage; // forgotten when the tab closes

export class ApiError extends Error {
  constructor(status, body) {
    super(body.message || body.error_description || "Some fields need a correction.");
    this.status = status;
    // {"json": {"field": ["message"]}} becomes {field: "message"}
    this.fields = {};
    for (const place of Object.values(body.errors || {})) {
      for (const [name, messages] of Object.entries(place)) {
        this.fields[name] = [].concat(messages).join(" ");
      }
    }
  }
}

export const loggedIn = () => Boolean(store.getItem("access"));

export function logOut() {
  store.clear();
}

async function askForToken(form) {
  const answer = await fetch(`${ROOT}/oauth/token`, { method: "POST", body: new URLSearchParams(form) });
  const body = await answer.json();
  if (!answer.ok) throw new ApiError(answer.status, body);
  store.setItem("access", body.access_token);
  if (body.refresh_token) store.setItem("refresh", body.refresh_token);
}

export const logIn = (email, password) => askForToken({ grant_type: "password", username: email, password });

let refreshing = null; // several calls that expire together share one refresh

async function send(method, path, body) {
  const headers = {};
  const access = store.getItem("access");
  if (access) headers.Authorization = `Bearer ${access}`;
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }
  let answer;
  try {
    answer = await fetch(ROOT + path, { method, headers, body });
  } catch {
    throw new ApiError(0, { message: "The server did not answer. Check your connection and try again." });
  }
  if (answer.status === 401 && access) {
    // The access token lives 15 minutes. Renew it once, then repeat the call.
    refreshing ??= askForToken({ grant_type: "refresh_token", refresh_token: store.getItem("refresh") || "" })
      .catch(logOut)
      .finally(() => (refreshing = null));
    await refreshing;
    return send(method, path, body && headers["Content-Type"] ? JSON.parse(body) : body);
  }
  if (!answer.ok) {
    throw new ApiError(answer.status, await answer.json().catch(() => ({ message: "Unexpected error." })));
  }
  return answer;
}

const json = async (...call) => {
  const answer = await send(...call);
  return answer.status === 204 ? null : answer.json();
};

export const api = {
  get: (path) => json("GET", path),
  post: (path, body) => json("POST", path, body),
  put: (path, body) => json("PUT", path, body),
  delete: (path) => json("DELETE", path),
  // Private files need the token, so an ordinary link cannot open them.
  file: async (path) => URL.createObjectURL(await (await send("GET", path)).blob()),
};
