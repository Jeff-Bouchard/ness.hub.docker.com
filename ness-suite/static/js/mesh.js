/* [hub] Console card "From anywhere · Skywire": this node's Skywire key, its owners and guests,
   and one-time pairing QR codes (owner: your phone; guest: a friend). Talks only to
   /api/console/mesh*, which answer this machine and the node's owners; the card stays hidden
   for everyone else. Codes are single use and expire after 15 minutes (mesh.py). */
(function () {
  "use strict";
  var card = document.getElementById("mesh");
  if (!card) return;
  var token = (document.querySelector('meta[name="ness-mesh-token"]') || {}).content || "";
  var timer = null;

  function el(id) { return document.getElementById(id); }
  function short(pk) { return pk ? pk.slice(0, 10) + "…" + pk.slice(-6) : "—"; }

  function api(path, body) {
    var opt = { credentials: "same-origin", headers: {} };
    if (body) {
      opt.method = "POST";
      opt.headers["Content-Type"] = "application/json";
      opt.headers["X-Mesh-Token"] = token;
      opt.body = JSON.stringify(body);
    }
    return fetch(path, opt).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw j; return j; });
    });
  }

  function render(st) {
    card.hidden = false;
    el("mesh-pk").textContent = st.pk || "no Skywire visor answering on this machine yet";
    el("mesh-wallet").textContent = st.wallet_node || "";
    el("mesh-wallet-row").hidden = el("mesh-wallet-note").hidden = !st.wallet_node;
    var can = !!(st.pk && st.port && token);
    el("mesh-own").disabled = !can;
    el("mesh-guest").disabled = !can;
    var ul = el("mesh-peers");
    ul.textContent = "";
    (st.peers || []).forEach(function (p) {
      var li = document.createElement("li");
      var who = document.createElement("span");
      who.innerHTML = "<b></b> <code></code>";
      who.querySelector("b").textContent = p.role === "owner" ? "Owner" : "Guest";
      who.querySelector("code").textContent = short(p.pk) + (p.pk === st.you ? "  (you)" : "");
      li.appendChild(who);
      if (token && p.pk !== st.you) {
        var b = document.createElement("button");
        b.type = "button"; b.className = "sb"; b.textContent = "Revoke";
        b.onclick = function () {
          if (!window.confirm("Remove this " + p.role + "? Their key loses access now.")) return;
          api("/api/console/mesh/revoke", { pk: p.pk }).then(load, fail);
        };
        li.appendChild(b);
      }
      ul.appendChild(li);
    });
  }

  function fail(e) {
    var msg = (e && e.error) || "request failed";
    el("mesh-qr-what").textContent = "Could not make a code: " + msg;
    el("mesh-qr").hidden = false;
  }

  function show(role) {
    api("/api/console/mesh/code", { role: role }).then(function (c) {
      var link = (c.links && c.links.browser) || "";
      el("mesh-qr").hidden = false;
      el("mesh-qr-role").textContent = role === "owner" ? "an owner (full console)" : "a guest";
      el("mesh-qr-what").textContent = role === "owner"
        ? "Scan this with your phone: from then on it opens this console from anywhere."
        : "Have your friend scan this: their key becomes a guest of this node.";
      el("mesh-qr-skynet").textContent = (c.links && c.links.skynet) || "";
      if (window.QRCode && link) {
        window.QRCode.toCanvas(el("mesh-canvas"), link, { width: 240, margin: 1 }, function () {});
      }
      var end = c.expires * 1000;
      if (timer) clearInterval(timer);
      timer = setInterval(function () {
        var s = Math.max(0, Math.round((end - Date.now()) / 1000));
        el("mesh-qr-left").textContent = Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2);
        if (!s) { clearInterval(timer); el("mesh-qr").hidden = true; load(); }
      }, 1000);
    }, fail);
  }

  function load() { api("/api/console/mesh").then(render, function () { card.hidden = true; }); }

  el("mesh-own").onclick = function () { show("owner"); };
  el("mesh-guest").onclick = function () { show("guest"); };
  load();
  setInterval(load, 30000);
})();
