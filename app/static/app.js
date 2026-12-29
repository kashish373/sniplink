// sessionStorage keeps the login until the tab is closed.
let token = sessionStorage.getItem("token");
let username = sessionStorage.getItem("username");

const $ = (id) => document.getElementById(id);

// textContent (never innerHTML) is used for all data, which prevents XSS.
function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

function showMessage(text, isError = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", isError);
  $("message").hidden = !text;
}

async function api(path, options = {}) {
  const headers = { ...options.headers };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`/api${path}`, { ...options, headers });
  if (response.status === 204) return null;

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && token) logOut();
    // Validation errors (422) come as a list; other errors are plain text.
    const detail = Array.isArray(data.detail) ? data.detail[0].msg : data.detail;
    throw new Error(detail || "Something went wrong");
  }
  return data;
}

function postJson(path, body) {
  return api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// Runs an action and shows any error on the page.
async function run(action) {
  showMessage("");
  try {
    await action();
  } catch (error) {
    showMessage(error.message, true);
  }
}

function showView() {
  $("auth-view").hidden = Boolean(token);
  $("app-view").hidden = !token;
  $("account").hidden = !token;
  $("current-user").textContent = username || "";
}

function logOut() {
  token = username = null;
  sessionStorage.clear();
  $("links").replaceChildren();
  $("stats").hidden = true;
  showView();
}

async function logIn(name, password) {
  const body = new URLSearchParams({ username: name, password });
  const data = await api("/auth/login", { method: "POST", body });
  token = data.access_token;
  username = name.toLowerCase();
  sessionStorage.setItem("token", token);
  sessionStorage.setItem("username", username);
  showView();
  await loadLinks();
}

function linkRow(link) {
  const row = element("li");

  const text = element("div", "", "link-text");
  const anchor = element("a", link.short_url);
  anchor.href = link.short_url;
  anchor.target = "_blank";
  let details = `${link.total_clicks} ${link.total_clicks === 1 ? "click" : "clicks"}`;
  if (link.expires_at) {
    const when = new Date(link.expires_at).toLocaleString();
    details += link.is_expired ? ` · Expired ${when}` : ` · Expires ${when}`;
  }
  text.append(anchor, element("div", link.target_url), element("div", details));

  const statsButton = element("button", "Stats", "plain");
  statsButton.onclick = () => run(() => showStats(link.code));

  // The first click asks for confirmation, the second one deletes.
  const deleteButton = element("button", "Delete", "plain danger");
  deleteButton.onclick = () => {
    if (deleteButton.textContent === "Delete") {
      deleteButton.textContent = "Confirm delete";
      return;
    }
    run(async () => {
      await api(`/links/${link.code}`, { method: "DELETE" });
      if ($("stats-code").textContent === link.code) $("stats").hidden = true;
      await loadLinks();
      showMessage("Link deleted");
    });
  };

  const actions = element("div", "", "actions");
  actions.append(statsButton, deleteButton);
  row.append(text, actions);
  return row;
}

async function loadLinks() {
  const links = await api("/links");
  $("links").replaceChildren(...links.map(linkRow));
  $("no-links").hidden = links.length > 0;
}

function showBars(list, items) {
  const highest = Math.max(...items.map((item) => item.clicks));
  const rows = items.map(({ label, clicks }) => {
    const row = element("li");
    const bar = element("div", "", "bar");
    bar.style.width = `${(clicks / highest) * 100}%`;
    row.append(bar, element("span", label), element("span", clicks));
    return row;
  });
  list.replaceChildren(...(rows.length ? rows : [element("li", "No clicks yet", "muted")]));
}

async function showStats(code) {
  const stats = await api(`/links/${code}/analytics`);
  $("stats-code").textContent = code;
  $("stats-total").textContent = stats.total_clicks;
  const days = stats.clicks_per_day.slice(-14);
  showBars($("stats-days"), days.map((d) => ({ label: d.day, clicks: d.clicks })));
  showBars($("stats-referrers"), stats.top_referrers.map((r) => ({ label: r.referrer, clicks: r.clicks })));
  $("stats").hidden = false;
  $("stats").scrollIntoView({ behavior: "smooth" });
  await loadLinks();
}

$("auth-form").onsubmit = (event) => {
  event.preventDefault();
  const form = event.target;
  const name = form.username.value;
  const password = form.password.value;
  run(async () => {
    if (event.submitter?.value === "register") {
      await postJson("/auth/register", { username: name, password });
    }
    await logIn(name, password);
    form.reset();
  });
};

$("link-form").onsubmit = (event) => {
  event.preventDefault();
  const form = event.target;
  const expires = form.expires_at.value;
  run(async () => {
    const link = await postJson("/links", {
      target_url: form.target_url.value,
      custom_code: form.custom_code.value || null,
      expires_at: expires ? new Date(expires).toISOString() : null,
    });
    form.reset();
    await loadLinks();
    showMessage(`Created ${link.short_url}`);
  });
};

$("logout").onclick = () => run(async () => logOut());

showView();
if (token) run(loadLinks);
