import "@/app/globals.css";
import { uiFontVariables } from "./ui-fonts";
import { auth } from "@clerk/nextjs/server";
import { isTheme, readerStyleKey, readPageStyle } from "@/lib/appearance";
import { cookies, headers } from "next/headers";
import { browserUiLanguage, isUiLang, uiDirection } from "./i18n/locales";
import { ClerkProvider } from "@clerk/nextjs";
import { SpeedInsights } from "@vercel/speed-insights/next";
import { Analytics } from "@vercel/analytics/next";

import { UserPreferencesProvider } from "@/components/UserPreferencesProvider";
import { BabelingAppProvider } from "./hooks/useBabelingApp";
import { MobileNavigation } from "@/components/mobile/MobileNavigation";
import { isBabelingApp } from "@/lib/isBabelingApp";
import { AppNav } from "@/components/AppNav";
import { getInitialPreferences } from "@/lib/server-api";
import { clerkAppearance } from "@/lib/clerkAppearance";
import { clerkLocalization } from "@/lib/clerkLocalization";

import {
  // Sans-serif
  Atkinson_Hyperlegible,
  Hanken_Grotesk,
  Host_Grotesk,
  Instrument_Sans,
  Inter,
  Onest,
  Schibsted_Grotesk,
  Source_Sans_3,
  // Serif
  EB_Garamond,
  Literata,
  Newsreader,
} from "next/font/google";
import localFont from "next/font/local";

// Sans-serif
// The design-language specimen also uses DM Sans.
const dm_sans = localFont({
  src: "../public/fonts/dm-sans/DMSans-Variable.ttf",
  weight: "100 1000",
  display: "swap",
  variable: "--font-dm_sans",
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

// Point --font-sans in globals.css at one of these variables to try it across the UI.
const instrumentSans = Instrument_Sans({
  subsets: ["latin"], variable: "--font-instrument-sans", display: "swap", preload: false,
});
const hostGrotesk = Host_Grotesk({
  subsets: ["latin"], variable: "--font-host-grotesk", display: "swap", preload: false,
});
const schibstedGrotesk = Schibsted_Grotesk({
  subsets: ["latin"], variable: "--font-schibsted-grotesk", display: "swap", preload: false,
});
const onest = Onest({
  subsets: ["latin"], variable: "--font-onest", display: "swap", preload: false,
});
const hankenGrotesk = Hanken_Grotesk({
  subsets: ["latin"], variable: "--font-hanken-grotesk", display: "swap", preload: false,
});

// Serif
const garamond = EB_Garamond({
  subsets: ["latin"], style: ["normal", "italic"],
  variable: "--font-eb-garamond", display: "swap", preload: false,
});
const literata = Literata({
  subsets: ["latin"], style: ["normal", "italic"],
  variable: "--font-literata", display: "swap", preload: false,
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
  // Missing static files can reach this layout without Clerk middleware.
  // Only the optional appearance lookup falls back to guest defaults.
  const [prefs, requestHeaders, jar, userId] = await Promise.all([
    getInitialPreferences(), headers(), cookies(), auth().then(session => session.userId).catch(() => null),
  ]);
  const app = isBabelingApp(requestHeaders);
  const browserLang = browserUiLanguage(requestHeaders.get("accept-language"));
  const initialUiLang = prefs?.uiLang && isUiLang(prefs.uiLang) ? prefs.uiLang : browserLang;
  const themeKey = `babeling.theme.${userId ?? "guest"}`;
  const localTheme = jar.get(themeKey)?.value;
  const initialTheme = isTheme(localTheme) ? localTheme : prefs?.theme ?? "system";
  const savedReaderStyle = jar.get(readerStyleKey)?.value;

  return (
    <html
      lang={initialUiLang} dir={uiDirection(initialUiLang)}
      data-babeling-app={app ? "" : undefined}
      suppressHydrationWarning
      className={`
        ${uiFontVariables}
        ${dm_sans.variable} ${atkinson.variable} ${sourceSans.variable} ${inter.variable}
        ${instrumentSans.variable} ${hostGrotesk.variable} ${schibstedGrotesk.variable} ${onest.variable} ${hankenGrotesk.variable}
        ${garamond.variable} ${literata.variable} ${newsreader.variable}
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
          appearance={clerkAppearance}
          localization={clerkLocalization(initialUiLang === "ar")}
          afterSignOutUrl="/"
          signUpFallbackRedirectUrl="/reading-setup"
        >
          <UserPreferencesProvider key={themeKey} themeKey={themeKey} hasInitialTheme={isTheme(localTheme) || !!prefs}
            initialPageStyle={savedReaderStyle ? readPageStyle(savedReaderStyle) : undefined} browserLang={browserLang} initialUiLang={initialUiLang} initialTheme={initialTheme}>
            <BabelingAppProvider value={app}>
              {app ? <MobileNavigation signedIn={!!userId} /> : <AppNav />}
              <main className="w-full h-full">{children}</main>
            </BabelingAppProvider>
          </UserPreferencesProvider>
        </ClerkProvider>
        {/* -------------------------
        * Vercel Performance Metrics
        * ------------------------- */}
        {process.env.VERCEL && <><SpeedInsights /><Analytics /></>}
      </body>
    </html>
  );
}
