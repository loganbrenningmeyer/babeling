import {
  Barlow_Semi_Condensed, Bricolage_Grotesque,
  Geist, Inter_Tight, Lexend, Nunito, Work_Sans,
} from "next/font/google";

const geist = Geist({ subsets: ["latin"], variable: "--font-geist", preload: false });
const interTight = Inter_Tight({ subsets: ["latin"], variable: "--font-inter-tight", preload: false });

const workSans = Work_Sans({ subsets: ["latin"], variable: "--font-work-sans", preload: false });
const barlow = Barlow_Semi_Condensed({ weight: ["400", "500", "600", "700"], subsets: ["latin"], variable: "--font-barlow-semi-condensed", preload: false });
const lexend = Lexend({ subsets: ["latin"], variable: "--font-lexend", preload: false });
const nunito = Nunito({ subsets: ["latin"], variable: "--font-nunito", preload: false });
const bricolage = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage-grotesque", preload: false });

export const uiFontVariables = [
  geist.variable,
  interTight.variable,
  workSans.variable,
  barlow.variable,
  lexend.variable,
  nunito.variable,
  bricolage.variable,
].join(" ");
