/* Staff Hoppie audit: no live polling, no station credentials in the browser. */
(() => {
  "use strict";
  const panel = document.getElementById("staffHoppieAudit");
  if (!panel) return;
  const view = document.getElementById("view-staff");
  const el = id => document.getElementById(id);
  const source = el("haSource"), status = el("haStatus"), callsign = el("haCallsign");
  const rows = el("haRows"), notice = el("haNotice"), paging = el("haPaging");
  const prev = el("haPrev"), next = el("haNext");
  let page = 1, generation = 0;
  const states = {
    inbox: ["pending", "processing", "done", "ignored", "review"],
    ops: ["sent", "failed", "unconfirmed", "printer"],
    printer: ["sent", "unconfirmed", "printer", "other"]
  };
  const descriptions = {
    inbox: "PACLD inbound receipts. Unsupported message bodies were intentionally discarded by the reliability patch. Done means request processing completed, not confirmed cockpit delivery.",
    ops: "Durable PACOPS departure/arrival acknowledgment outcomes, including after filing. Callsign and full body are not stored in this journal. Time is the last recorded update.",
    printer: "Hoppie-related messages in active booking printers only. These entries can disappear when a booking is filed or canceled; this is not a permanent outbound journal."
  };
  const labels = {
    sent: "Relay accepted", unconfirmed: "Delivery unconfirmed",
    failed: "Failed", printer: "Printer only", other: "Other result",
    pending: "Pending", processing: "Processing", done: "Processed",
    ignored: "Ignored", review: "Needs review"
  };
  const clear = () => {
    generation++;
    rows.replaceChildren();
    notice.textContent = "";
    paging.textContent = "";
    prev.disabled = next.disabled = true;
  };
  const active = () => panel.open && !view.hidden;
  function options() {
    status.replaceChildren(new Option("All statuses", ""));
    for (const key of states[source.value]) status.add(new Option(labels[key] || key, key));
    callsign.disabled = source.value !== "inbox";
    if (callsign.disabled) callsign.value = "";
    el("haDescription").textContent = descriptions[source.value];
  }
  function td(tr, value, pre = false) {
    const cell = tr.insertCell();
    if (pre) {
      const block = document.createElement("div");
      block.style.whiteSpace = "pre-wrap";
      block.style.overflowWrap = "anywhere";
      block.textContent = value || "—";
      cell.appendChild(block);
    } else {
      cell.textContent = value == null || value === "" ? "—" : String(value);
    }
  }
  function utc(value) {
    if (value == null || !Number.isFinite(Number(value))) return "—";
    const date = new Date(Number(value) * 1000);
    return Number.isNaN(date.getTime()) ? "—" : date.toISOString().replace("T", " ").replace(".000Z", "Z");
  }
  async function load() {
    if (!active()) return;
    clear();
    const token = generation;
    notice.textContent = "Loading saved journal…";
    const params = new URLSearchParams({
      source: source.value, status: status.value,
      callsign: callsign.disabled ? "" : callsign.value.trim().toUpperCase(),
      page: String(page), size: "50"
    });
    try {
      const res = await fetch("/api/staff/hoppie/audit?" + params, {
        credentials: "same-origin", cache: "no-store", headers: {"Accept": "application/json"}
      });
      const data = await res.json();
      if (token !== generation || !active()) return;
      if (!res.ok) throw new Error(data.error || "Unable to load journal");
      for (const msg of data.rows) {
        const tr = rows.insertRow();
        td(tr, utc(msg.at));
        td(tr, msg.station);
        td(tr, msg.direction === "in" ? "IN" : "OUT");
        td(tr, msg.callsign);
        td(tr, msg.kind);
        td(tr, labels[msg.status] || msg.status);
        td(tr, msg.body, true);
        td(tr, msg.detail, true);
        td(tr, msg.pilot_id);
        td(tr, utc(msg.booking_at));
        td(tr, msg.ref);
      }
      notice.textContent = data.rows.length ? "" : "No matching journal entries.";
      paging.textContent = "Page " + data.page;
      prev.disabled = data.page <= 1;
      next.disabled = !data.has_more;
    } catch (error) {
      if (token === generation && active()) notice.textContent = error.message || "Unable to load journal";
    }
  }
  panel.addEventListener("toggle", () => {
    if (active()) { page = 1; load(); } else clear();
  });
  source.addEventListener("change", () => { options(); page = 1; load(); });
  status.addEventListener("change", () => { page = 1; load(); });
  el("haFilters").addEventListener("submit", event => {
    event.preventDefault(); page = 1; load();
  });
  el("haRefresh").addEventListener("click", () => load());
  prev.addEventListener("click", () => { if (page > 1) { page--; load(); } });
  next.addEventListener("click", () => { page++; load(); });
  new MutationObserver(() => {
    if (view.hidden) { panel.open = false; clear(); }
  }).observe(view, {attributes: true, attributeFilter: ["hidden"]});
  options();
})();
