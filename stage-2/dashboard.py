"""The operations dashboard page (GET /dashboard).

One self-contained HTML document: styles and script are inline, nothing is
loaded from another host. The page reads the fleet from the service's own
GET /summary and GET /exposures with the ops token typed into the page.
The server only has to return render_dashboard() as text/html, without a token.
"""

ECOSYSTEMS = ("plain", "wren", "heron", "crane")
EXPOSURE_ROWS = 50

DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Exposure dashboard</title>
<style>
  :root { --ink:#1b2430; --muted:#566272; --line:#d3d9e0; --bg:#f4f6f8; --card:#fff;
          --accent:#0b5cad; --bad:#a4161a; --warn:#8a5a00; }
  * { box-sizing: border-box; }
  body { margin:0; font:16px/1.45 system-ui, sans-serif; color:var(--ink); background:var(--bg); }
  main { max-width:960px; margin:0 auto; padding:16px; }
  h1 { font-size:1.4rem; margin:0 0 12px; }
  h2 { font-size:1.05rem; margin:0 0 8px; }
  section { background:var(--card); border:1px solid var(--line); border-radius:8px;
            padding:14px; margin-bottom:16px; }
  [hidden] { display:none !important; }
  .row { display:flex; flex-wrap:wrap; gap:8px; align-items:flex-end; }
  label { display:flex; flex-direction:column; gap:4px; font-size:.85rem; color:var(--muted); }
  input, select, button { font:inherit; padding:8px 10px; border:1px solid #8a95a3;
                          border-radius:6px; background:#fff; color:var(--ink); min-height:40px; }
  input { min-width:0; width:100%; max-width:22rem; }
  button { background:var(--accent); border-color:var(--accent); color:#fff; cursor:pointer; }
  button.secondary { background:#fff; color:var(--accent); }
  button:disabled { opacity:.6; cursor:progress; }
  :focus-visible { outline:3px solid #f59e0b; outline-offset:2px; }
  .error { margin-top:10px; padding:8px 10px; border:1px solid var(--bad); border-radius:6px;
           color:var(--bad); background:#fdecec; }
  .status { margin-top:8px; color:var(--muted); font-size:.9rem; min-height:1.3em; }
  dl.summary { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr));
               gap:10px; margin:0; }
  dl.summary div { border:1px solid var(--line); border-radius:6px; padding:8px 10px; }
  dl.summary dt { font-size:.8rem; color:var(--muted); }
  dl.summary dd { margin:0; font-size:1.4rem; font-weight:600; font-variant-numeric:tabular-nums; }
  #exposures { display:flex; flex-direction:column; gap:6px; margin-top:12px; }
  .exposure { display:grid; grid-template-columns:minmax(0,1.4fr) minmax(0,1fr) auto auto;
              gap:4px 12px; align-items:center; padding:8px 10px;
              border:1px solid var(--line); border-radius:6px; }
  .exposure .id { grid-column:1 / -1; font-size:.8rem; color:var(--muted); overflow-wrap:anywhere; }
  .exposure span { overflow-wrap:anywhere; }
  .state { font-weight:600; font-size:.8rem; }
  .state-exploited { color:var(--bad); }
  .state-overdue { color:var(--warn); }
  .state-open { color:var(--muted); }
  .empty { color:var(--muted); padding:8px 0; }
  @media (max-width:560px) {
    .exposure { grid-template-columns:1fr 1fr; }
    input { max-width:none; }
  }
</style>
</head>
<body>
<main>
  <h1>Exposure dashboard</h1>

  <section aria-labelledby="access-h">
    <h2 id="access-h">Operations access</h2>
    <form id="access" class="row" autocomplete="off">
      <label>Ops token
        <input data-testid="dashboard-token" id="token" type="password" autocomplete="off">
      </label>
      <button data-testid="dashboard-open" id="open" type="submit">Open</button>
      <button data-testid="dashboard-refresh" id="refresh" type="button" class="secondary">Refresh</button>
    </form>
    <div data-testid="dashboard-error" id="error" class="error" role="alert" hidden></div>
    <div id="status" class="status" role="status" aria-live="polite">Enter the ops token and choose Open.</div>
  </section>

  <div id="fleet" hidden>
    <section aria-labelledby="summary-h">
      <h2 id="summary-h">Summary</h2>
      <dl class="summary">
        <div><dt>Day</dt><dd data-testid="summary-day"></dd></div>
        <div><dt>Open exposures</dt><dd data-testid="summary-open-exposures"></dd></div>
        <div><dt>Overdue</dt><dd data-testid="summary-overdue"></dd></div>
        <div><dt>Exploited and open</dt><dd data-testid="summary-exploited-open"></dd></div>
        <div><dt>Risk</dt><dd data-testid="summary-risk"></dd></div>
      </dl>
    </section>

    <section aria-labelledby="exp-h">
      <h2 id="exp-h">Exposures</h2>
      <label>Ecosystem
        <select data-testid="exposures-ecosystem" id="ecosystem">
          <option value="">Every ecosystem</option>
          <option value="plain">plain</option>
          <option value="wren">wren</option>
          <option value="heron">heron</option>
          <option value="crane">crane</option>
        </select>
      </label>
      <div id="exposures-note" class="status"></div>
      <div data-testid="exposures" id="exposures"></div>
    </section>
  </div>
</main>
<script>
(function () {
  "use strict";
  var ROWS = 50;
  var $ = function (id) { return document.getElementById(id); };
  var token = $("token"), openBtn = $("open"), refreshBtn = $("refresh");
  var errorBox = $("error"), statusBox = $("status"), fleet = $("fleet");
  var ecosystem = $("ecosystem"), list = $("exposures"), note = $("exposures-note");
  var opened = false, ticket = 0;

  function field(testid, value) {
    document.querySelector('[data-testid="' + testid + '"]').textContent = String(value);
  }
  function showError(message) {
    opened = false;
    fleet.hidden = true;
    list.textContent = "";
    errorBox.textContent = message;
    errorBox.hidden = false;
    statusBox.textContent = "";
  }
  function busy(on) {
    openBtn.disabled = refreshBtn.disabled = on;
    if (on) { statusBox.textContent = "Loading\\u2026"; }
  }
  function get(path, tok) {
    return fetch(path, { headers: { Authorization: "Bearer " + tok }, cache: "no-store" })
      .then(function (r) {
        return r.json().catch(function () { return null; }).then(function (body) {
          return { ok: r.ok, status: r.status, body: body };
        });
      });
  }
  function el(tag, cls, text, testid) {
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (text !== undefined) { e.textContent = text; }
    if (testid) { e.setAttribute("data-testid", testid); }
    return e;
  }
  function state(x) { return x.exploited ? "exploited" : (x.overdue ? "overdue" : "open"); }

  function render(summary, exposures) {
    field("summary-day", summary.day);
    field("summary-open-exposures", summary.open_exposures);
    field("summary-overdue", summary.overdue);
    field("summary-exploited-open", summary.exploited_open);
    field("summary-risk", summary.risk);
    list.textContent = "";
    exposures.slice(0, ROWS).forEach(function (x) {
      var key = x.deployment_id + "/" + x.advisory_id;
      var row = el("div", "exposure", undefined, "exposure-" + key);
      row.appendChild(el("span", "id", key));
      row.appendChild(el("span", "", (x.ecosystem || "plain") + " " + x.package, "exposure-" + key + "-package"));
      row.appendChild(el("span", "", String(x.version), "exposure-" + key + "-version"));
      row.appendChild(el("span", "", String(x.fix_by), "exposure-" + key + "-due"));
      var st = state(x);
      row.appendChild(el("span", "state state-" + st, st, "exposure-" + key + "-state"));
      list.appendChild(row);
    });
    note.textContent = exposures.length === 0
      ? "No open exposures" + (ecosystem.value ? " in " + ecosystem.value : "") + "."
      : (exposures.length >= ROWS ? "Showing the first " + ROWS + " exposures." : "");
    fleet.hidden = false;
    errorBox.hidden = true;
    statusBox.textContent = "Updated.";
  }

  function load() {
    var mine = ++ticket, tok = token.value;
    var query = "?limit=" + ROWS + (ecosystem.value ? "&ecosystem=" + encodeURIComponent(ecosystem.value) : "");
    busy(true);
    Promise.all([get("/summary", tok), get("/exposures" + query, tok)]).then(function (r) {
      if (mine !== ticket) { return; }
      if (r[0].status === 401 || r[0].status === 403 || r[1].status === 401 || r[1].status === 403) {
        showError("That is not the ops token. Check it and try again.");
      } else if (!r[0].ok || !r[1].ok || !r[0].body || !r[1].body) {
        showError("The fleet could not be read (HTTP " + (r[0].ok ? r[1].status : r[0].status) + "). Try again.");
      } else {
        opened = true;
        render(r[0].body, r[1].body.exposures || []);
      }
    }, function () {
      if (mine === ticket) { showError("The service could not be reached. Try again."); }
    }).then(function () {
      if (mine === ticket) { busy(false); }
    });
  }

  $("access").addEventListener("submit", function (e) { e.preventDefault(); load(); });
  refreshBtn.addEventListener("click", function () {
    if (opened) { load(); } else { statusBox.textContent = "Choose Open first; Refresh works once the fleet is shown."; }
  });
  ecosystem.addEventListener("change", function () { if (opened) { load(); } });
})();
</script>
</body>
</html>
"""


def render_dashboard() -> bytes:
    """The page, as the bytes to send with Content-Type text/html; charset=utf-8."""
    return DASHBOARD_HTML.encode("utf-8")
