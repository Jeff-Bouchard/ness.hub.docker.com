/* TempMail page: buttons used to carry inline onclick="fn()" attributes, which a
   strict CSP (script-src 'self') refuses to run. They now carry data-action="fn";
   this one listener calls the same page functions. Only names listed here run. */
(function () {
  "use strict";
  var ALLOWED = ["copyPayAddress", "togglePayQr", "closePay", "confirmPay", "createMailbox",
    "openPayForSelected", "copyAddress", "showPlansForUpgrade", "inboxPrev", "inboxNext", "closeReader"];
  document.addEventListener("click", function (ev) {
    var t = ev.target;
    var self = t && t.closest ? t.closest("[data-action-self]") : null;
    if (self && ev.target === self) {
      var s = self.getAttribute("data-action-self");
      if (ALLOWED.indexOf(s) !== -1 && typeof window[s] === "function") window[s]();
      return;
    }
    var plan = t && t.closest ? t.closest(".plan[data-plan]") : null;
    if (plan && typeof window.selectPlan === "function") { window.selectPlan(plan.getAttribute("data-plan")); return; }
    var msg = t && t.closest ? t.closest(".msg[data-msg-id]") : null;
    if (msg && typeof window.openMessage === "function") { window.openMessage(Number(msg.getAttribute("data-msg-id"))); return; }
    var btn = t && t.closest ? t.closest("[data-action]") : null;
    if (!btn) return;
    var name = btn.getAttribute("data-action");
    if (ALLOWED.indexOf(name) !== -1 && typeof window[name] === "function") window[name]();
  });
  // Inbox rows are role="button": Enter and Space open them too.
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Enter" && ev.key !== " ") return;
    var msg = ev.target && ev.target.closest ? ev.target.closest(".msg[data-msg-id]") : null;
    if (msg && msg === ev.target && typeof window.openMessage === "function") {
      ev.preventDefault();
      window.openMessage(Number(msg.getAttribute("data-msg-id")));
    }
  });
})();
