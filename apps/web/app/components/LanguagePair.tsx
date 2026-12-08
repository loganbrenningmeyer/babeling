"use client";

import { BookOpen } from "lucide-react";
import { getLangLabel } from "@/app/i18n/messages";
import { getLangColors } from "@/lib/langs";
import { useMessages } from "@/app/hooks/useMessages";

export function LanguagePair({ reading, reference, compact = false, colorReference = false }: {
  reading: string;
  reference?: string | null;
  compact?: boolean;
  colorReference?: boolean;
}) {
  const { browse, langs } = useMessages();
  const readingName = getLangLabel(reading, langs);
  const referenceName = reference && getLangLabel(reference, langs);
  return <span className="inline-flex flex-wrap items-center gap-x-1.5 font-folio text-xs">
    <span title={`${browse.readingLanguage}: ${readingName}`}
      className={`inline-flex items-center gap-1 font-semibold ${getLangColors(reading)?.text ?? ""}`}>
      <BookOpen aria-hidden="true" size={14} />
      <span className="sr-only">{browse.readingLanguage}: {readingName}</span>
      <span data-language-name aria-hidden="true">{compact ? reading.toUpperCase() : readingName}</span>
    </span>
    {reference && referenceName && <span title={`${browse.reference}: ${referenceName}`} className="inline-flex items-center gap-1.5 text-muted-foreground">
      <span aria-hidden="true" className="h-3 border-l border-border-strong" />
      <span className="sr-only">{browse.reference}: {referenceName}</span>
      <span data-language-name aria-hidden="true" className={colorReference ? getLangColors(reference)?.text : undefined}>
        {compact ? reference.toUpperCase() : referenceName}
      </span>
    </span>}
  </span>;
}
