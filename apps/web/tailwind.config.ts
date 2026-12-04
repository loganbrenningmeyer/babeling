import type { Config } from "tailwindcss";
import typography from "@tailwindcss/typography";

export default {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        navigation: ['"Helvetica Neue"', "Arial", "sans-serif"],
        folio: ["ui-monospace", '"SFMono-Regular"', "Consolas", "monospace"],
        reading: ['"Iowan Old Style"', "Palatino", '"Palatino Linotype"', "Georgia", "serif"],
        ui: ["system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [typography],
} satisfies Config;
