const C = window.RP_CONFIG || {};
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let token = sessionStorage.getItem("rp_token");

function show() {
  const on = !!token;
  $("#login").classList.toggle("hidden", on);
  ["#issueCard", "#bulkCard", "#listCard", "#logout"].forEach((id) => $(id).classList.toggle("hidden", !on));
  if (on) load();
}

async function signIn(username, password) {
  const r = await fetch(`https://cognito-idp.${C.region}.amazonaws.com/`, {
    method: "POST",
    headers: { "Content-Type": "application/x-amz-json-1.1", "X-Amz-Target": "AWSCognitoIdentityProviderService.InitiateAuth" },
    body: JSON.stringify({ AuthFlow: "USER_PASSWORD_AUTH", ClientId: C.clientId, AuthParameters: { USERNAME: username, PASSWORD: password } }),
  });
  const j = await r.json();
  if (!r.ok) throw new Error(j.message || "Sign in failed");
  if (!j.AuthenticationResult) throw new Error("This account needs a permanent password (run create-user.ps1).");
  token = j.AuthenticationResult.IdToken;
  sessionStorage.setItem("rp_token", token);
}

function logout() { token = null; sessionStorage.removeItem("rp_token"); show(); }

async function api(path, method = "GET", body) {
  const r = await fetch(C.apiUrl + path, {
    method,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: body && JSON.stringify(body),
  });
  if (r.status === 401) { logout(); throw new Error("Session expired, please sign in again"); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || j.message || `Error ${r.status}`);
  return j;
}

async function busy(form, msgEl, fn) {
  const btn = form.querySelector("button");
  btn.disabled = true; msgEl.className = "msg"; msgEl.textContent = "Working…";
  try { msgEl.innerHTML = await fn(); }
  catch (e) { msgEl.className = "msg err"; msgEl.textContent = e.message; }
  finally { btn.disabled = false; }
}

const data = (form) => Object.fromEntries(new FormData(form));

async function load() {
  const rows = $("#rows");
  try {
    const { items } = await api("/certs");
    rows.innerHTML = items.length ? items.map((c) => `
      <tr>
        <td>${esc(c.name)}</td><td>${esc(c.event)}</td><td>${esc(c.date)}</td>
        <td><span class="pill ${esc(c.status)}">${c.status === "VALID" ? "Valid" : "Withdrawn"}</span></td>
        <td><div class="row">
          <a href="${C.apiUrl}/pdf/${esc(c.id)}" target="_blank">PDF</a>
          <a href="verify.html?id=${esc(c.id)}" target="_blank">Verify</a>
          ${c.status === "VALID" ? `<button class="danger" data-id="${esc(c.id)}">Withdraw</button>` : ""}
        </div></td>
      </tr>`).join("") : `<tr><td colspan="5" class="empty">No certificates yet. Issue your first one above.</td></tr>`;
  } catch (e) {
    rows.innerHTML = `<tr><td colspan="5" class="empty">${esc(e.message)}</td></tr>`;
  }
}

$("#loginForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const f = data(e.target);
  busy(e.target, $("#loginMsg"), async () => { await signIn(f.u.trim(), f.p); show(); return ""; });
});

$("#issueForm").addEventListener("submit", (e) => {
  e.preventDefault();
  busy(e.target, $("#issueMsg"), async () => {
    const c = await api("/certs", "POST", data(e.target));
    e.target.name.value = ""; e.target.email.value = "";
    load();
    const mail = c.email ? ` · email ${esc(c.email)}` : "";
    return `Issued ✓ <a href="${C.apiUrl}/pdf/${esc(c.id)}" target="_blank">Open PDF</a> · <a href="verify.html?id=${esc(c.id)}" target="_blank">Verify page</a>${mail}`;
  });
});

$("#bulkForm").addEventListener("submit", (e) => {
  e.preventDefault();
  busy(e.target, $("#bulkMsg"), async () => {
    const f = data(e.target);
    const file = $("#csvFile").files[0];
    if (file) f.csv = await file.text();
    const r = await api("/bulk", "POST", f);
    setTimeout(load, 5000);
    return `Started: ${r.count} certificate(s) are being issued by Step Functions. The list refreshes in a few seconds.`;
  });
});

$("#rows").addEventListener("click", async (e) => {
  const id = e.target.dataset.id;
  if (!id) return;
  const reason = prompt("Why are you withdrawing this certificate?");
  if (reason === null) return;
  e.target.disabled = true;
  try { await api(`/certs/${id}/revoke`, "POST", { reason }); } catch (err) { alert(err.message); }
  load();
});

$("#refresh").addEventListener("click", load);
$("#logout").addEventListener("click", (e) => { e.preventDefault(); logout(); });
document.querySelectorAll('input[type="date"]').forEach((i) => (i.value = new Date().toISOString().slice(0, 10)));
show();
