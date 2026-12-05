(() => {
  const supported = new Set(["en", "ar"]);
  const cookie = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("sekmet-language="))
    ?.split("=")[1];
  const saved = localStorage.getItem("sekmet-language");
  const browser = navigator.language.toLowerCase().startsWith("ar") ? "ar" : "en";
  const initial = supported.has(saved) ? saved : supported.has(cookie) ? cookie : browser;

  function selectLanguage(language) {
    const selected = supported.has(language) ? language : "en";
    document.documentElement.lang = selected;
    document.documentElement.dir = selected === "ar" ? "rtl" : "ltr";
    const title = document.querySelector("title[data-title-en][data-title-ar]");
    if (title) {
      document.title = selected === "ar" ? title.dataset.titleAr : title.dataset.titleEn;
    }
    document.querySelectorAll("[data-lang]").forEach((element) => {
      element.hidden = element.dataset.lang !== selected;
    });
    document.querySelectorAll("[data-select-language]").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.selectLanguage === selected));
    });
    document
      .querySelectorAll('a[href="/login/start"], a[href^="/login/start?"]')
      .forEach((link) => {
        const url = new URL(link.href, window.location.href);
        url.searchParams.set("kc_locale", selected);
        link.href = `${url.pathname}${url.search}`;
      });
    localStorage.setItem("sekmet-language", selected);
    const host = window.location.hostname;
    const hostParts = host.split(".");
    const multiPartSecondLevel = new Set(["co", "com", "org", "net", "gov", "edu", "ac", "mil", "med", "hosp"]);
    let domainAttr = "";
    if (hostParts.length >= 2 && !/^\d+(\.\d+){3}$/.test(host)) {
      const keep =
        hostParts.length >= 3 &&
        hostParts[hostParts.length - 1].length === 2 &&
        multiPartSecondLevel.has(hostParts[hostParts.length - 2])
          ? 3
          : 2;
      if (hostParts.length >= keep) {
        domainAttr = `; Domain=.${hostParts.slice(-keep).join(".")}`;
      }
    }
    const secureAttr = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `sekmet-language=${selected}${domainAttr}; Path=/; Max-Age=31536000${secureAttr}; SameSite=Lax`;
    // Plone/SENAITE consumes this standard locale cookie. It is derived from,
    // not an alternative to, the canonical SEKMET language preference above.
    document.cookie = `I18N_LANGUAGE=${selected}${domainAttr}; Path=/; Max-Age=31536000${secureAttr}; SameSite=Lax`;
  }

  document.querySelectorAll("[data-select-language]").forEach((button) => {
    button.addEventListener("click", () => selectLanguage(button.dataset.selectLanguage));
  });
  selectLanguage(initial);
})();
