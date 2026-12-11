"use client";

import { useEffect, useId, useRef, useState } from "react";
import { BrokenSeam } from "@/components/BrokenSeam";
import { Check, ChevronDown } from "lucide-react";
import { useMessages } from "@/app/hooks/useMessages";
import { toUiLang } from "@/app/i18n/messages";
import { TRANSLATION_LANGS } from "@/types/langs";
import { palette } from "@/lib/palette";
import styles from "./ConnectedLanguageStudy.module.css";

const treatments = {
  fold: "Folded tab",
  rail: "Index strip",
  caret: "Expanding caret",
} as const;
type Treatment = keyof typeof treatments;

function LanguageWord({ phrase, value, other, change, treatment }: {
  treatment: Treatment; phrase: string; value: string; other: string; change: (lang: string) => void;
}) {
  const m = useMessages();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLSpanElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLSpanElement>(null);
  const id = useId();
  const [before, after] = phrase.split("{language}");
  const name = m.langs[toUiLang(value)];

  useEffect(() => {
    if (!open) return;
    panel.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]')?.focus({ preventScroll: true });
    const dismiss = (event: PointerEvent) => {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", dismiss, true);
    return () => document.removeEventListener("pointerdown", dismiss, true);
  }, [open]);

  function close() {
    setOpen(false);
    trigger.current?.focus({ preventScroll: true });
  }

  return <span>{before}<span ref={root} className={styles.control} data-open={open}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}>
    <button ref={trigger} type="button" className={styles.word} aria-label={phrase.replace("{language}", name)}
      aria-haspopup="listbox" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}
      onKeyDown={event => {
        if (event.key === "ArrowDown" || event.key === "ArrowUp") { event.preventDefault(); setOpen(true); }
      }}>{name}<ChevronDown aria-hidden="true" /></button>
    <span className={styles.surface} ref={panel} id={id} inert={!open} aria-hidden={!open}
      role="listbox" aria-orientation={treatment === "rail" ? "horizontal" : "vertical"} aria-label={phrase.replace("{language}", name)}
      onKeyDown={event => {
        if (event.key === "Escape") { event.preventDefault(); close(); return; }
        const options = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>("button:enabled"));
        const index = options.indexOf(document.activeElement as HTMLButtonElement);
        let next: number;
        switch (event.key) {
          case "Enter":
          case " ":
            event.preventDefault();
            options[index]?.click();
            return;
          case "ArrowRight": if (treatment !== "rail") return;
            next = (index + 1) % options.length; break;
          case "ArrowLeft": if (treatment !== "rail") return;
            next = (index - 1 + options.length) % options.length; break;
          case "ArrowDown": next = (index + 1) % options.length; break;
          case "ArrowUp": next = (index - 1 + options.length) % options.length; break;
          case "Home": next = 0; break;
          case "End": next = options.length - 1; break;
          default: return;
        }
        event.preventDefault();
        options[next]?.focus();
      }}>
      <span className={styles.clip}><span className={styles.options}>
        {TRANSLATION_LANGS.map(lang => <button key={lang} type="button" role="option" tabIndex={-1}
          aria-selected={lang === value} disabled={lang === other} onClick={() => { change(lang); close(); }}>
          {m.langs[toUiLang(lang)]}{lang === value && <Check aria-hidden="true" size={14} />}
        </button>)}
      </span></span>
    </span>
  </span>{after}</span>;
}

export function ConnectedLanguageStudy({ showPaper }: { showPaper: boolean }) {
  const [treatment, setTreatment] = useState<Treatment>("fold");
  const [source, setSource] = useState("en");
  const [target, setTarget] = useState("es");
  const m = useMessages();

  return <section id="connected-language-selector" className="mt-6 scroll-mt-6">
    <h4 className="mb-2 font-medium">Language selector studies</h4>
    <fieldset className={styles.switcher}>
      <legend className="sr-only">Selector treatment</legend>
      {(Object.keys(treatments) as Treatment[]).map(key =>
        <label key={key}><input type="radio" name="selector-treatment" checked={key === treatment}
          onChange={() => setTreatment(key)} />{treatments[key]}</label>)}
    </fieldset>
    <div key={treatment} data-treatment={treatment} className={`${styles.preview} bg-paper font-sans text-[24px] leading-8 text-ink`}>
      <BrokenSeam leftColor={showPaper ? palette.paperIndexBlue : "transparent"}
        rightColor={showPaper ? palette.ochre : "transparent"} seamColor={showPaper ? palette.paper : "transparent"}
        autoShiftPx={8} offset={3} warp={50} breakHeight={35} gap={5}
        content={{
          left: <span className={showPaper ? styles.blueSide : "text-ink"}><LanguageWord treatment={treatment} phrase={m.upload.sourceLang} value={source} other={target} change={setSource} /></span>,
          right: <LanguageWord treatment={treatment} phrase={m.upload.targetLang} value={target} other={source} change={setTarget} />,
        }} />
    </div>
  </section>;
}
