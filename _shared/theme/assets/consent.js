/* Cookie consent (GDPR/ePrivacy). Stores the reader's choice locally and never
   sends anything before a choice is made.

   To add analytics or advertising later, put the loader inside loadOptionalScripts()
   below: it runs only when the reader chose "Accept all". */
(function () {
  var KEY = "cookie-consent-v1";
  var banner = document.getElementById("cookie-banner");

  function read() {
    try {
      var raw = localStorage.getItem(KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (e) {
      return null;
    }
  }

  function save(choice) {
    try {
      localStorage.setItem(KEY, JSON.stringify({ choice: choice, ts: new Date().toISOString() }));
    } catch (e) {}
  }

  function loadOptionalScripts() {
    /* Example, kept disabled until an ad network or analytics account is added:
       var s = document.createElement("script");
       s.async = true;
       s.src = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-XXXXXXXXXXXXXXXX";
       s.crossOrigin = "anonymous";
       document.head.appendChild(s);
    */
  }

  var stored = read();
  if (!stored && banner) {
    banner.hidden = false;
  }
  if (stored && stored.choice === "all") {
    loadOptionalScripts();
  }

  if (banner) {
    banner.addEventListener("click", function (event) {
      var target = event.target.closest("[data-consent]");
      if (!target) return;
      var choice = target.getAttribute("data-consent");
      save(choice);
      banner.hidden = true;
      if (choice === "all") loadOptionalScripts();
    });
  }

  /* Lets the privacy page re-open the choice. */
  window.resetCookieConsent = function () {
    try {
      localStorage.removeItem(KEY);
    } catch (e) {}
    if (banner) banner.hidden = false;
  };
})();
