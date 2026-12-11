import { headers } from "next/headers";
import { getInitialPreferences } from "@/lib/server-api";
import { browserUiLanguage, isUiLang } from "./locales";
import { messages } from "./messages";

export async function getServerMessages() {
  const [prefs, requestHeaders] = await Promise.all([getInitialPreferences(), headers()]);
  const locale = prefs?.uiLang && isUiLang(prefs.uiLang)
    ? prefs.uiLang
    : browserUiLanguage(requestHeaders.get("accept-language"));

  return messages[locale];
}
