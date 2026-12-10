/* NESS Console — tabs + Red Team tab. Talks only to this suite's own
   /api/console/redteam/* endpoints; nothing leaves the machine. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var token = (document.querySelector('meta[name="ness-console-token"]') || {}).content || "";
  var tabs = { console: [$("ctab-console"), $("tab-console")], redteam: [$("ctab-redteam"), $("tab-redteam")] };
  if (!tabs.redteam[0] || !tabs.redteam[1]) return;

  function show(name) {
    Object.keys(tabs).forEach(function (k) {
      var on = k === name;
      tabs[k][0].classList.toggle("on", on);
      tabs[k][0].setAttribute("aria-selected", on ? "true" : "false");
      tabs[k][1].hidden = !on;
    });
    try { sessionStorage.setItem("ness-console-tab", name); } catch (e) { /* storage may be off */ }
    if (name === "redteam") poll(true);
  }
  tabs.console[0].addEventListener("click", function () { show("console"); });
  tabs.redteam[0].addEventListener("click", function () { show("redteam"); });
  if (location.hash === "#redteam") show("redteam");
  else { try { if (sessionStorage.getItem("ness-console-tab") === "redteam") show("redteam"); } catch (e) { /* ignore */ } }

  var out = $("rt-out"), last = 0, timer = null, state = "idle", runStarted = null;
  var SEV = ["critical", "high", "medium", "low", "info", "pass"];

  function api(path, body) {
    var opt = { headers: { "X-Console-Token": token }, cache: "no-store", credentials: "same-origin" };
    if (body !== undefined) { opt.method = "POST"; opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
    return fetch(path, opt).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { j._status = r.status; return j; });
    });
  }

  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  function setState(s, run) {
    state = s;
    var b = $("rt-state");
    b.className = "rt-state " + s;
    var label = s;
    if (run && run.mode) label += " · " + (run.mode === "live" ? "this suite" : "scratch copy") + (run.aggressive ? " · aggressive" : "");
    if (s === "running" && run && run.started) label += " · " + Math.round(run.now - run.started) + "s";
    if (run && run.error && s !== "running") label += " · " + run.error;
    b.textContent = label;
    tabs.redteam[0].classList.toggle("running", s === "running");
    $("rt-run").disabled = s === "running";
    $("rt-stop").disabled = s !== "running";
    Array.prototype.forEach.call(document.querySelectorAll('input[name="rt-mode"], #rt-aggressive'), function (i) { i.disabled = s === "running"; });
  }

  function renderSummary(sm) {
    var box = $("rt-findings");
    box.textContent = "";
    if (!sm) { $("rt-score").hidden = true; $("rt-report").hidden = true; return; }
    $("rt-score").hidden = false;
    $("rt-report").hidden = false;
    $("rt-report").href = "/console/redteam/report?t=" + encodeURIComponent(token);
    var g = $("rt-grade"); g.textContent = sm.grade == null ? "–" : sm.grade;
    g.parentNode.className = "rt-grade " + (sm.grade >= 8 ? "good" : sm.grade >= 5 ? "mid" : "");
    var c = sm.counts || {}, bypass = (c.critical || 0) + (c.high || 0);
    var v = $("rt-verdict");
    v.textContent = bypass ? bypass + " critical/high issue(s) need attention" : "no critical/high exploitable bypass found";
    v.className = bypass ? "s-high" : "s-pass";
    var counts = $("rt-counts"); counts.textContent = "";
    SEV.forEach(function (s) { counts.appendChild(el("span", "s-" + s, s + " " + (c[s] || 0))); });
    $("rt-meta").textContent = "score " + sm.score + "/100 · " + (sm.target || "") + " · " + (sm.generated || "") +
      (sm.duration_sec != null ? " · " + sm.duration_sec + "s" : "") + (sm.aggressive ? " · aggressive" : "");
    (sm.findings || []).forEach(function (f) {
      if (f.severity === "pass") return;
      var d = el("details", "rt-f s-" + f.severity);
      var s = el("summary");
      s.appendChild(el("span", "sev s-" + f.severity, f.severity));
      s.appendChild(el("span", "prb", f.probe));
      s.appendChild(el("span", null, f.title));
      d.appendChild(s);
      var body = el("div", "body");
      if (f.detail) body.appendChild(el("div", null, f.detail));
      if (f.evidence) body.appendChild(el("pre", null, f.evidence));
      if (f.remediation) body.appendChild(el("div", "fix", "Fix: " + f.remediation));
      var tags = [f.cwe, f.owasp].filter(Boolean).join(" · ");
      if (tags) body.appendChild(el("div", "rt-meta", tags));
      d.appendChild(body);
      box.appendChild(d);
    });
    var passes = (sm.findings || []).filter(function (f) { return f.severity === "pass"; }).length;
    if (passes) box.appendChild(el("div", "rt-meta", passes + " checks passed (listed in the full report)"));
  }

  function poll(force) {
    if (tabs.redteam[1].hidden && state !== "running" && !force) return;
    api("/api/console/redteam/status?since=" + last).then(function (j) {
      if (j._status === 403) { $("rt-lock").hidden = false; $("rt-controls").hidden = true; setState("locked"); return; }
      if (j.available === false) { $("rt-lock").hidden = false; $("rt-lock").textContent = "redteam/engine/run.py — not found in this suite."; $("rt-run").disabled = true; }
      var follow = out.scrollTop + out.clientHeight >= out.scrollHeight - 8;
      (j.lines || []).forEach(function (l) { out.appendChild(document.createTextNode(l.s + "\n")); });
      last = j.last || last;
      if (follow) out.scrollTop = out.scrollHeight;
      var run = j.run || {};
      if (run.started !== runStarted) { runStarted = run.started; }
      setState(run.state || "idle", run);
      if (run.state !== "running") renderSummary(j.summary);
      clearTimeout(timer);
      timer = setTimeout(poll, run.state === "running" ? 1000 : 6000);
    }).catch(function () { clearTimeout(timer); timer = setTimeout(poll, 4000); });
  }

  $("rt-run").addEventListener("click", function () {
    var mode = (document.querySelector('input[name="rt-mode"]:checked') || {}).value || "scratch";
    var aggressive = $("rt-aggressive").checked;
    if (mode === "live" && !window.confirm("Attack THIS running suite? Its rate limits on 127.0.0.1 will be spent for a few minutes.")) return;
    out.textContent = ""; last = 0;
    renderSummary(null);
    api("/api/console/redteam/run", { mode: mode, aggressive: aggressive }).then(function (j) {
      if (!j.ok) { out.textContent = "> " + (j.message || j.error || ("HTTP " + j._status)) + "\n"; return; }
      setState("running", { mode: mode, aggressive: aggressive });
      poll(true);
    });
  });
  $("rt-stop").addEventListener("click", function () { api("/api/console/redteam/stop", {}).then(function () { poll(true); }); });
})();
