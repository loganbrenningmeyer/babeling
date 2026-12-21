"use client";

import { browserUiLanguage, uiDirection } from "./i18n/locales";
import { recovery } from "./i18n/recovery";

export default function GlobalError() {
  const lang = browserUiLanguage(typeof navigator === "undefined" ? null : navigator.language);
  const copy = recovery[lang];
  return <html lang={lang} dir={uiDirection(lang)}><body style={{ font: "1rem system-ui", padding: "12vh 8vw" }}>
    <main style={{ maxWidth: "30rem", margin: "auto" }}>
      <strong>Babeling</strong>
      <h1 role="alert">{copy.crash}</h1>
      <button style={{ font: "inherit", padding: "0.75rem", marginInlineEnd: "1rem" }}
        onClick={() => window.location.reload()}>{copy.retry}</button>
      <a href="/browse">{copy.browse}</a>
    </main>
  </body></html>;
}
