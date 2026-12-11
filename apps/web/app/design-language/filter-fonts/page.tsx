"use client";

import { useState } from "react";
import { LANG_COLOR_BY_CODE, TRANSLATION_LANGS } from "@/types/langs";
import { cn } from "@/lib/utils";
import { en } from "@/app/i18n/messages";

const specimens = [
  ["Geist", "var(--font-geist)"],
  ["Inter", "var(--font-inter)"],
  ["Instrument Sans", "var(--font-instrument-sans)"],
  ["Inter Tight", "var(--font-inter-tight)"],
  ["Hanken Grotesk", "var(--font-hanken-grotesk)"],
  ["DM Sans", "var(--font-dm_sans)"],
  ["Work Sans", "var(--font-work-sans)"],
  ["Source Sans 3", "var(--font-source-sans)"],
  ["Atkinson Hyperlegible Next", "var(--font-atkinson-hyperlegible-next)"],
  ["Barlow Semi Condensed", "var(--font-barlow-semi-condensed)"],
  ["Lexend", "var(--font-lexend)"],
  ["Nunito", "var(--font-nunito)"],
  ["Bricolage Grotesque", "var(--font-bricolage-grotesque)"],
];

export default function FilterFontsPage() {
  const [selected, setSelected] = useState<string[]>(["es"]);

  function toggle(code: string) {
    setSelected(current => current.includes(code) ? current.filter(item => item !== code) : [...current, code]);
  }

  return (
    <article className="mx-auto max-w-[62rem] px-4 py-8 sm:px-8 sm:py-12">
      <header className="mb-6 border-b border-foreground pb-4">
        <h1 className="font-serif text-3xl sm:text-4xl">Language filter typefaces</h1>
      </header>
      {specimens.map(([name, family]) => (
        <section key={name} aria-label={name} className="grid gap-2 border-b border-border py-4 sm:grid-cols-[10rem_minmax(0,1fr)] sm:items-center sm:gap-6">
          <h2 className="font-sans text-sm font-semibold">
            {name}
          </h2>
          <div style={{ fontFamily: family }}>
            <div className="mb-1 text-xs text-muted-foreground">{en.upload.importEbook.language}</div>
            <div role="group" aria-label={en.upload.importEbook.language} className="grid grid-cols-5 divide-x divide-foreground/30 border border-foreground/50">
              {TRANSLATION_LANGS.map(code => {
                const active = selected.includes(code);
                const colors = LANG_COLOR_BY_CODE[code];
                return (
                  <button
                    key={code}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggle(code)}
                    className={cn("min-h-9 min-w-0 cursor-pointer border-b-2 px-1 text-[13px] font-normal leading-snug focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue sm:text-sm",
                      colors.text, colors.hoverBg, active ? [colors.bg, "border-b-current"] : "border-b-transparent")}
                  >
                    {en.langs[code]}
                  </button>
                );
              })}
            </div>
          </div>
        </section>
      ))}
    </article>
  );
}
