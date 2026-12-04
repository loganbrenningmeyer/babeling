import "./globals.css";
import { ClerkProvider } from "@clerk/nextjs";
import { SpeedInsights } from "@vercel/speed-insights/next";
import { Analytics } from "@vercel/analytics/next";

import { UserPreferencesProvider } from "@/components/UserPreferencesProvider";
import { AppNav } from "@/components/AppNav";
import { getInitialTheme } from "@/lib/server-api";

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
  const initialTheme = await getInitialTheme();

  return (
    <html
      lang="en"
      className={`${dm_sans.variable} ${spectral.variable} ${sourceSans.variable} ${inter.variable}${initialTheme === "dark" ? " dark" : ""}`}
    >
      <body className="font-ui min-h-screen antialiased">
        <ClerkProvider
          afterSignOutUrl="/"
        >
          <UserPreferencesProvider initialTheme={initialTheme ?? "system"}>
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
