/* Reads the server values a page needs from <script type="application/json"
   id="ness-page-config"> (data, never executed) and exposes them as the globals
   the page scripts already use. Lets script-src be 'self' with no inline code. */
(function () {
  "use strict";
  var el = document.getElementById("ness-page-config");
  if (!el) return;
  var cfg;
  try { cfg = JSON.parse(el.textContent || "{}"); } catch (e) { cfg = {}; }
  Object.keys(cfg).forEach(function (k) {
    if (/^[A-Z][A-Z0-9_]*$/.test(k)) {
      Object.defineProperty(window, k, { value: cfg[k], writable: false, configurable: false, enumerable: true });
    }
  });
})();
