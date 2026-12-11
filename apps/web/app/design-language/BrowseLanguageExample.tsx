"use client";

import { useState } from "react";
import { LanguageOptions } from "@/app/(protected)/browse/feature/components/LanguageOptions";
import { useMessages } from "@/app/hooks/useMessages";
import { TRANSLATION_LANGS } from "@/types/langs";
import { toUiLang } from "@/app/i18n/messages";

export function BrowseLanguageExample() {
  const m = useMessages();
  const [selected, setSelected] = useState<string[]>(["fr"]);
  return (
    <div className="mt-4">
      <p className="mb-1 font-mono text-xs text-muted-foreground">{m.browse.readingLanguage}</p>
      <LanguageOptions label={m.browse.readingLanguage} languages={TRANSLATION_LANGS}
        selected={selected} name={code => m.langs[toUiLang(code)]}
        onToggle={code => setSelected(current => current.includes(code)
          ? current.filter(value => value !== code) : [...current, code])}
        className="flex w-fit max-w-full flex-wrap [&>button]:px-3" />
    </div>
  );
}
