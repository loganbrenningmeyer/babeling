import "@/app/globals.css";
import { uiFontVariables } from "./ui-fonts";
import { auth } from "@clerk/nextjs/server";
import { isTheme, readerStyleKey, readPageStyle } from "@/lib/appearance";
import { cookies, headers } from "next/headers";
import { browserUiLanguage, isUiLang } from "./i18n/locales";
import { ClerkProvider } from "@clerk/nextjs";
import { SpeedInsights } from "@vercel/speed-insights/next";
import { Analytics } from "@vercel/analytics/next";

import { UserPreferencesProvider } from "@/components/UserPreferencesProvider";
import { AppNav } from "@/components/AppNav";
import { getInitialPreferences } from "@/lib/server-api";

import { Inter, Newsreader, Source_Sans_3, EB_Garamond, Literata, Atkinson_Hyperlegible } from "next/font/google";
import localFont from "next/font/local";

// The design-language specimen also uses DM Sans.
const dm_sans = localFont({
  src: "../public/fonts/dm-sans/DMSans-Variable.ttf",
  weight: "100 1000",
  display: "swap",
  variable: "--font-dm_sans",
});

const garamond = EB_Garamond({
  subsets: ["latin"], style: ["normal", "italic"],
  variable: "--font-eb-garamond", display: "swap", preload: false,
});
const literata = Literata({
  subsets: ["latin"], style: ["normal", "italic"],
  variable: "--font-literata", display: "swap", preload: false,
});
const atkinson = Atkinson_Hyperlegible({
  subsets: ["latin"], style: ["normal", "italic"], weight: ["400", "700"],
  variable: "--font-atkinson-hyperlegible", display: "swap", preload: false,
});
const sourceSans = Source_Sans_3({
  subsets: ["latin"], variable: "--font-source-sans", display: "swap", preload: false,
});
const inter = Inter({
  subsets: ["latin"], variable: "--font-inter", display: "swap", preload: false,
});
const newsreader = Newsreader({
  subsets: ["latin", "latin-ext"],
  style: ["normal", "italic"],
  axes: ["opsz"],
  variable: "--font-newsreader",
  display: "swap",
});

export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Resolve the saved theme before the first render to reduce theme flicker.
  const [prefs, requestHeaders, jar, { userId }] = await Promise.all([getInitialPreferences(), headers(), cookies(), auth()]);
  const browserLang = browserUiLanguage(requestHeaders.get("accept-language"));
  const initialUiLang = prefs?.uiLang && isUiLang(prefs.uiLang) ? prefs.uiLang : browserLang;
  const themeKey = `babeling.theme.${userId ?? "guest"}`;
  const localTheme = jar.get(themeKey)?.value;
  const initialTheme = isTheme(localTheme) ? localTheme : prefs?.theme ?? "system";
  const savedReaderStyle = jar.get(readerStyleKey)?.value;

  return (
    <html
      lang={initialUiLang}
      suppressHydrationWarning
      className={`
        ${uiFontVariables}
        ${dm_sans.variable}
        ${garamond.variable} ${literata.variable} ${atkinson.variable}
        ${sourceSans.variable}
        ${inter.variable}
        ${newsreader.variable}
        ${initialTheme === "dark" ? " dark" : ""}
      `}
    >
      <head>
        {initialTheme === "system" && <script dangerouslySetInnerHTML={{ __html:
          'document.documentElement.classList.toggle("dark",matchMedia("(prefers-color-scheme: dark)").matches)'
        }} />}
      </head>
      <body className="font-sans min-h-screen antialiased">
        <ClerkProvider
          afterSignOutUrl="/"
          signUpFallbackRedirectUrl="/reading-setup"
        >
          <UserPreferencesProvider key={themeKey} themeKey={themeKey} hasInitialTheme={isTheme(localTheme) || !!prefs}
            initialPageStyle={savedReaderStyle ? readPageStyle(savedReaderStyle) : undefined} browserLang={browserLang} initialUiLang={initialUiLang} initialTheme={initialTheme}>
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
