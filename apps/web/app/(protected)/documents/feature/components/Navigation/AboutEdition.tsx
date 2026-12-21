"use client";

import { useState } from "react";
import { Info } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import type { UiLang } from "@/app/i18n/locales";

const labels = {
  en: ["About this edition", "Source", "License", "Edition and credits", "Notes", "Glossary", "Supplement", "Retry", "Selected readings"],
  es: ["Sobre esta edición", "Fuente", "Licencia", "Edición y créditos", "Notas", "Glosario", "Suplemento", "Reintentar", "Lecturas escogidas"],
  fr: ["À propos de cette édition", "Source", "Licence", "Édition et crédits", "Notes", "Glossaire", "Supplément", "Réessayer", "Extraits choisis"],
  de: ["Über diese Ausgabe", "Quelle", "Lizenz", "Ausgabe und Mitwirkende", "Anmerkungen", "Glossar", "Anhang", "Erneut versuchen", "Ausgewählte Texte"],
  it: ["Informazioni sull’edizione", "Fonte", "Licenza", "Edizione e crediti", "Note", "Glossario", "Supplemento", "Riprova", "Brani scelti"],
};

type Edition = {
  source_family: string;
  source_urls: string[];
  edition_notes: Record<string, string[]>;
  original_lang: string;
};

export const licenseUrl = "https://www.gutenberg.org/policy/license.html";

export function AboutEdition({ bookId, lang, title }: { bookId: string; lang: UiLang; title?: string }) {
  const [heading, source, license, credits, notes, glossary, supplement, retry, selection] = labels[lang];
  const [data, setData] = useState<Edition>();
  const [failed, setFailed] = useState(false);
  async function load() {
    setFailed(false);
    try {
      const response = await fetch(`/api/catalog/${encodeURIComponent(bookId)}/edition`, { cache: "no-store" });
      if (!response.ok) throw new Error();
      setData(await response.json());
    } catch {
      setFailed(true);
    }
  }

  const groups: [string, string[]][] = [
    [license, ["PG header", "PG end", "PG license"]],
    [credits, ["Edition metadata", "Illustration credit", "Transcription"]],
    [notes, ["Notes", "Commentary"]],
    [glossary, ["Glossary"]],
    [supplement, ["Supplementary fables"]],
  ];
  return (
    <Dialog onOpenChange={open => { if (open && !data) void load(); }}>
      <DialogTrigger className="flex shrink-0 cursor-pointer items-center gap-2 border-t border-border py-4 text-left text-sm font-medium hover:underline">
        <Info className="size-4" aria-hidden />{heading}
      </DialogTrigger>
      <DialogContent className="max-h-[85dvh] overflow-y-auto rounded-none sm:max-w-xl">
        <DialogTitle>{heading}</DialogTitle>
        <DialogDescription>{title}{bookId === "platero-y-yo" && ` · ${selection}`}</DialogDescription>
        {failed ? <button className="underline" onClick={load}>{retry}</button> : !data ? <div role="status">…</div> : (
          <div className="text-sm leading-relaxed">
            <p className="font-medium">{source} · {data.source_family}</p>
            {data.source_urls.filter(url => /^https?:\/\//.test(url)).map(url => (
              <a className="block wrap-anywhere underline" key={url} href={url} target="_blank" rel="noreferrer">{url}</a>
            ))}
            {data.source_family === "Project Gutenberg" && (
              <a className="block pt-2 underline" href={licenseUrl} target="_blank" rel="noreferrer">Project Gutenberg · {license}</a>
            )}
            <div className="mt-4 divide-y border-y">
              {groups.map(([label, keys]) => {
                const entries = keys.flatMap(key => data.edition_notes[key] ?? []);
                return entries.length > 0 && (
                  <details key={label}>
                    <summary className="cursor-pointer py-3 font-medium">{label}</summary>
                    <div className="space-y-3 pb-4 whitespace-pre-wrap wrap-anywhere">
                      {entries.map((entry, i) => <p lang={label === license ? "en" : data.original_lang} key={i}>{entry}</p>)}
                    </div>
                  </details>
                );
              })}
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
