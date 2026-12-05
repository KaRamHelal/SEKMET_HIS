(() => {
  const selected = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("sekmet-language="))
    ?.split("=")[1];

  if (!new Set(["en", "ar"]).has(selected)) {
    return;
  }

  window.addEventListener("DOMContentLoaded", () => {
    const current = document.documentElement.lang.toLowerCase().split("-")[0];
    if (current === selected) {
      return;
    }

    const localeUrl = Array.from(document.querySelectorAll("a[href], option[value]"))
      .map((control) => {
        try {
          return new URL(control.href || control.value, window.location.href);
        } catch (_error) {
          return null;
        }
      })
      .find((url) => url?.searchParams.get("kc_locale") === selected);

    if (localeUrl) {
      window.location.replace(localeUrl.href);
    }
  });
})();
