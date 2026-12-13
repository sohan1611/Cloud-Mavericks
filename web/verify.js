const C = window.RP_CONFIG || {};
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const LABELS = {
  GENUINE: ["✔", "Genuine", "The signature was checked with AWS KMS. This record has not been changed."],
  TAMPERED: ["✖", "Tampered", "The stored record does not match its digital signature. Do not trust it."],
  WITHDRAWN: ["⚠", "Withdrawn", "The issuer has withdrawn this certificate."],
  NOT_FOUND: ["?", "Not found", "No certificate has this ID. It may be fake."],
};
let current = null;

async function check(id) {
  id = id.trim().toLowerCase();
  history.replaceState(null, "", `?id=${encodeURIComponent(id)}`);
  const box = $("#result");
  box.classList.remove("hidden");
  box.innerHTML = "Checking…";
  $("#fileMsg").textContent = "";
  try {
    const r = await fetch(`${C.apiUrl}/verify/${encodeURIComponent(id)}`);
    current = await r.json().catch(() => ({ status: "NOT_FOUND" }));
  } catch {
    box.innerHTML = `<p class="msg err">Could not reach the server. Check your connection.</p>`;
    return;
  }
  render(current);
}

function render(c) {
  const [icon, title, sub] = LABELS[c.status] || LABELS.NOT_FOUND;
  let html = `<div class="badge ${esc(c.status)}"><span class="icon">${icon}</span><div>${title}<small>${sub}</small></div></div>`;
  if (c.name) {
    const withdrawn = c.status === "WITHDRAWN"
      ? `<dt>Withdrawn on</dt><dd>${new Date(c.revoked_at * 1000).toLocaleDateString()}</dd><dt>Reason</dt><dd>${esc(c.reason)}</dd>` : "";
    html += `<dl>
      <dt>Awarded to</dt><dd>${esc(c.name)}</dd>
      <dt>Event</dt><dd>${esc(c.event)}</dd>
      <dt>Issued by</dt><dd>${esc(c.issuer)}</dd>
      <dt>Date</dt><dd>${esc(c.date)}</dd>${withdrawn}
      <dt>Certificate ID</dt><dd>${esc(c.id)}</dd>
    </dl>
    <div class="row"><a href="${C.apiUrl}/pdf/${esc(c.id)}" target="_blank">Download the original PDF</a></div>`;
  }
  $("#result").innerHTML = html;
  $("#fileCard").classList.toggle("hidden", !c.pdf_sha256);
}

$("#pdfFile").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file || !current) return;
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  const ok = hex === current.pdf_sha256;
  const msg = $("#fileMsg");
  msg.className = ok ? "msg" : "msg err";
  msg.innerHTML = ok
    ? `<strong style="color:var(--ok)">✔ This file is the original.</strong> Not a single byte has changed.`
    : `<strong>✖ This file has been changed</strong> or belongs to a different certificate.`;
});

$("#idForm").addEventListener("submit", (e) => { e.preventDefault(); check($("#certId").value); });
const id = new URLSearchParams(location.search).get("id");
if (id) { $("#certId").value = id; check(id); }
