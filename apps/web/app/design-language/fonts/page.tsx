import {
  Golos_Text,
  Manrope,
  Figtree,
  Spline_Sans,
  Space_Grotesk,
  IBM_Plex_Sans,
  Plus_Jakarta_Sans,
  Atkinson_Hyperlegible_Next,
  Source_Serif_4,
  Lora,
  Crimson_Pro,
  Libre_Baskerville,
  Merriweather,
  Fraunces,
  Bitter,
  Spectral,
  Alegreya,
  Geist_Mono,
  JetBrains_Mono,
  Source_Code_Pro,
  Roboto_Mono,
  Inconsolata,
  Fira_Code,
  Red_Hat_Mono,
  Spline_Sans_Mono,
  Space_Mono,
  DM_Mono,
  Noto_Sans_Mono,
} from "next/font/google";
import FontComparison from "./FontComparison";

// sans
const golosText = Golos_Text({ subsets: ["latin"], preload: false });
const manrope = Manrope({ subsets: ["latin"], preload: false });
const figtree = Figtree({ subsets: ["latin"], preload: false });
const splineSans = Spline_Sans({ subsets: ["latin"], preload: false });
const spaceGrotesk = Space_Grotesk({ subsets: ["latin"], preload: false });
const iBMPlexSans = IBM_Plex_Sans({ subsets: ["latin"], preload: false });
const plusJakartaSans = Plus_Jakarta_Sans({ subsets: ["latin"], preload: false });
const atkinsonHyperlegibleNext = Atkinson_Hyperlegible_Next({ subsets: ["latin"], preload: false });

// serif
const sourceSerif4 = Source_Serif_4({ subsets: ["latin"], preload: false, style: ["normal", "italic"] });
const lora = Lora({ subsets: ["latin"], preload: false, style: ["normal", "italic"] });
const crimsonPro = Crimson_Pro({ subsets: ["latin"], preload: false, style: ["normal", "italic"] });
const libreBaskerville = Libre_Baskerville({
  subsets: ["latin"],
  preload: false,
  style: ["normal", "italic"],
});
const merriweather = Merriweather({ subsets: ["latin"], preload: false, style: ["normal", "italic"] });
const fraunces = Fraunces({ subsets: ["latin"], preload: false, style: ["normal", "italic"] });
const bitter = Bitter({ subsets: ["latin"], preload: false, style: ["normal", "italic"] });
const spectral = Spectral({
  subsets: ["latin"],
  preload: false,
  style: ["normal", "italic"],
  weight: ["400", "500", "600", "700"],
});
const alegreya = Alegreya({ subsets: ["latin"], preload: false, style: ["normal", "italic"] });

// mono
const geistMono = Geist_Mono({ subsets: ["latin"], preload: false });
const jetBrainsMono = JetBrains_Mono({ subsets: ["latin"], preload: false });
const sourceCodePro = Source_Code_Pro({ subsets: ["latin"], preload: false });
const robotoMono = Roboto_Mono({ subsets: ["latin"], preload: false });
const inconsolata = Inconsolata({ subsets: ["latin"], preload: false });
const firaCode = Fira_Code({ subsets: ["latin"], preload: false });
const redHatMono = Red_Hat_Mono({ subsets: ["latin"], preload: false });
const splineSansMono = Spline_Sans_Mono({ subsets: ["latin"], preload: false });
const spaceMono = Space_Mono({ subsets: ["latin"], preload: false, weight: ["400", "700"] });
const dMMono = DM_Mono({ subsets: ["latin"], preload: false, weight: ["400", "500"] });
const notoSansMono = Noto_Sans_Mono({ subsets: ["latin"], preload: false });

const families = {
  sans: {
    "Instrument Sans": "var(--font-instrument-sans)",
    "Host Grotesk": "var(--font-host-grotesk)",
    "Schibsted Grotesk": "var(--font-schibsted-grotesk)",
    Onest: "var(--font-onest)",
    "Hanken Grotesk": "var(--font-hanken-grotesk)",
    Geist: "var(--font-geist)",
    "Bricolage Grotesque": "var(--font-bricolage-grotesque)",
    Inter: "var(--font-inter)",
    "Inter Tight": "var(--font-inter-tight)",
    "DM Sans": "var(--font-dm_sans)",
    "Source Sans 3": "var(--font-source-sans)",
    "Atkinson Hyperlegible": "var(--font-atkinson-hyperlegible)",
    "Barlow Semi Condensed": "var(--font-barlow-semi-condensed)",
    Lexend: "var(--font-lexend)",
    Nunito: "var(--font-nunito)",
    "Work Sans": "var(--font-work-sans)",
    "Golos Text": golosText.style.fontFamily,
    Manrope: manrope.style.fontFamily,
    Figtree: figtree.style.fontFamily,
    "Spline Sans": splineSans.style.fontFamily,
    "Space Grotesk": spaceGrotesk.style.fontFamily,
    "IBM Plex Sans": iBMPlexSans.style.fontFamily,
    "Plus Jakarta Sans": plusJakartaSans.style.fontFamily,
    "Atkinson Hyperlegible Next": atkinsonHyperlegibleNext.style.fontFamily,
  },
  serif: {
    Newsreader: "var(--font-newsreader)",
    "EB Garamond": "var(--font-eb-garamond)",
    Literata: "var(--font-literata)",
    "Source Serif 4": sourceSerif4.style.fontFamily,
    Lora: lora.style.fontFamily,
    "Crimson Pro": crimsonPro.style.fontFamily,
    "Libre Baskerville": libreBaskerville.style.fontFamily,
    Merriweather: merriweather.style.fontFamily,
    Fraunces: fraunces.style.fontFamily,
    Bitter: bitter.style.fontFamily,
    Spectral: spectral.style.fontFamily,
    Alegreya: alegreya.style.fontFamily,
  },
  mono: {
    "IBM Plex Mono": '"IBM Plex Mono"',
    "Geist Mono": geistMono.style.fontFamily,
    "JetBrains Mono": jetBrainsMono.style.fontFamily,
    "Source Code Pro": sourceCodePro.style.fontFamily,
    "Roboto Mono": robotoMono.style.fontFamily,
    Inconsolata: inconsolata.style.fontFamily,
    "Fira Code": firaCode.style.fontFamily,
    "Red Hat Mono": redHatMono.style.fontFamily,
    "Spline Sans Mono": splineSansMono.style.fontFamily,
    "Space Mono": spaceMono.style.fontFamily,
    "DM Mono": dMMono.style.fontFamily,
    "Noto Sans Mono": notoSansMono.style.fontFamily,
  },
};

export default function FontsPage() {
  return <FontComparison families={families} />;
}
