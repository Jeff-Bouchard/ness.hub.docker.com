/* NESS Onboarding page: QR step + "not found" marks. Local only, no network. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var input = $("qr-in"), out = $("qr-out"), meta = $("qr-meta"), ecl = $("qr-ecl"), save = $("qr-svg");
  var svg = "";

  function render() {
    var text = input.value.replace(/\s+$/, "");
    svg = ""; save.disabled = true; out.textContent = "";
    if (typeof QR === "undefined") {
      meta.textContent = "QR encoder — not found (../ness-suite/static/js/wormhole-qr.js)";
      meta.className = "meta err"; return;
    }
    if (!text) { meta.textContent = "empty"; meta.className = "meta"; return; }
    var bytes = new TextEncoder().encode(text).length;
    try {
      var q = QR.encode(text, { ecl: ecl.value });
      svg = QR.toSVG(q, { scale: 4, label: "QR code of the pasted text" });
      out.innerHTML = svg;
      meta.textContent = bytes + " bytes · version " + q.version + " · " + q.size + "×" + q.size + " · level " + q.ecl;
      meta.className = "meta ok";
      save.disabled = false;
    } catch (e) {
      meta.textContent = bytes + " bytes — too long for one QR at level " + ecl.value + " (" + (e.message || e) + ")";
      meta.className = "meta err";
    }
  }
  input.addEventListener("input", render);
  ecl.addEventListener("change", render);
  $("qr-clear").addEventListener("click", function () { input.value = ""; render(); input.focus(); });
  save.addEventListener("click", function () {
    if (!svg) return;
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
    a.download = "ness-onboarding-qr.svg";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  });
  render();
})();
