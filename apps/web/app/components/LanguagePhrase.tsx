"use client";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
} from "@/components/ui/select";
import { toUiLang } from "@/app/i18n/messages";
import { useMessages } from "@/app/hooks/useMessages";
import { TRANSLATION_LANGS } from "@/types/langs";

import { LanguageOptionLabel, languageTriggerClass } from "@/app/components/LanguageOptionLabel";

export function LanguagePhrase({ phrase, value, other, onChange }: {
  phrase: string;
  value: string;
  other: string;
  onChange: (language: string) => void;
}) {
  const m = useMessages();
  const [before, after] = phrase.split("{language}");
  const language = m.langs[toUiLang(value)];
  return (
    <span className="inline-flex flex-wrap items-baseline gap-x-1">
      {before.trim()}
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger
          aria-label={phrase.replace("{language}", language)}
          className={languageTriggerClass}
        >
          {language}
        </SelectTrigger>
        <SelectContent position="popper" align="start">
          {TRANSLATION_LANGS.map((lang) => (
            <SelectItem
              key={lang}
              value={lang}
              textValue={m.langs[toUiLang(lang)]}
              disabled={lang === other}
              className="group focus:bg-muted focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring"
            >
              <LanguageOptionLabel code={lang} label={m.langs[toUiLang(lang)]} />
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {after.trim()}
    </span>
  );
}
