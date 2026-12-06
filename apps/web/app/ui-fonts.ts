import {
  Atkinson_Hyperlegible_Next, Barlow_Semi_Condensed, Bricolage_Grotesque,
  Geist, Hanken_Grotesk, Instrument_Sans, Inter_Tight, Lexend, Nunito, Work_Sans,
} from "next/font/google";

const geist = Geist({ subsets: ["latin"], variable: "--font-geist", preload: false });
const instrument = Instrument_Sans({ subsets: ["latin"], variable: "--font-instrument-sans", preload: false });
const interTight = Inter_Tight({ subsets: ["latin"], variable: "--font-inter-tight", preload: false });
const hanken = Hanken_Grotesk({ subsets: ["latin"], variable: "--font-hanken-grotesk", preload: false });

const workSans = Work_Sans({ subsets: ["latin"], variable: "--font-work-sans", preload: false });
const barlow = Barlow_Semi_Condensed({ weight: ["400", "500", "600", "700"], subsets: ["latin"], variable: "--font-barlow-semi-condensed", preload: false });
const lexend = Lexend({ subsets: ["latin"], variable: "--font-lexend", preload: false });
const nunito = Nunito({ subsets: ["latin"], variable: "--font-nunito", preload: false });
const bricolage = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage-grotesque", preload: false });

export const uiFontVariables = [
  geist.variable,
  instrument.variable,
  interTight.variable,
  hanken.variable,
  workSans.variable,
  barlow.variable,
  lexend.variable,
  nunito.variable,
  bricolage.variable,
].join(" ");
