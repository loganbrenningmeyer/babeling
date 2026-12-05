import "@/app/globals.css";
import { headers } from "next/headers";
import { browserUiLanguage, isUiLang } from "./i18n/locales";
import { ClerkProvider } from "@clerk/nextjs";
import { SpeedInsights } from "@vercel/speed-insights/next";
import { Analytics } from "@vercel/analytics/next";

import { UserPreferencesProvider } from "@/components/UserPreferencesProvider";
import { AppNav } from "@/components/AppNav";
import { getInitialPreferences } from "@/lib/server-api";

import { DM_Sans, Inter, Source_Sans_3, Spectral } from "next/font/google";

// DM Sans remains available as an explicit reader preference.
const dm_sans = DM_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
  variable: "--font-dm_sans",
});

const spectral = Spectral({
  subsets: ["latin"], weight: ["400", "600"], style: ["normal", "italic"],
  variable: "--font-spectral", display: "swap", preload: false,
});
const sourceSans = Source_Sans_3({
  subsets: ["latin"], variable: "--font-source-sans", display: "swap", preload: false,
});
const inter = Inter({
  subsets: ["latin"], variable: "--font-inter", display: "swap", preload: false,
});

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Resolve the saved theme before the first render to reduce theme flicker.
  const [prefs, requestHeaders] = await Promise.all([getInitialPreferences(), headers()]);
  const browserLang = browserUiLanguage(requestHeaders.get("accept-language"));
  const initialUiLang = prefs?.uiLang && isUiLang(prefs.uiLang) ? prefs.uiLang : browserLang;
  const initialTheme = prefs?.theme;

  return (
    <html
      lang={initialUiLang}
      className={`${dm_sans.variable} ${spectral.variable} ${sourceSans.variable} ${inter.variable}${initialTheme === "dark" ? " dark" : ""}`}
    >
      <body className="font-ui min-h-screen antialiased">
        <ClerkProvider
          afterSignOutUrl="/"
        >
          <UserPreferencesProvider browserLang={browserLang} initialUiLang={initialUiLang} initialTheme={initialTheme ?? "system"}>
            <AppNav />

            <main className="w-full h-full">{children}</main>
          </UserPreferencesProvider>
        </ClerkProvider>
        {/* -------------------------
        * Vercel Performance Metrics
        * ------------------------- */}
        <SpeedInsights />
        <Analytics />
      </body>
    </html>
  );
}
