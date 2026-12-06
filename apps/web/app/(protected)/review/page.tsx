"use client";

import Link from "next/link";
import { useState } from "react";
import { BookSearch } from "@/app/components/BookSearch";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { useMessages } from "@/app/hooks/useMessages";
import { getLangLabel } from "@/app/i18n/messages";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { LanguageOptions } from "../browse/feature/components/LanguageOptions";
import { useRecentGlossaryItems } from "../library/feature/hooks/useRecentGlossaryItems";

import { VocabularyCard } from "./feature/components/VocabularyCard";

function searchable(text: string) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

export default function Review() {
  const m = useMessages();
  const prefs = useUserPreferences();
  const { glossaryItems, loading, error, reload } = useRecentGlossaryItems();
  const [selection, setSelection] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const language = selection ?? prefs.tgtLang ?? "all";
  const languages = new Set(glossaryItems.map(item => item.tgtLang));
  if (prefs.tgtLang) languages.add(prefs.tgtLang);
  const languageName = (code: string) => code === "all" ? m.browse.allLanguages : getLangLabel(code, m.langs);
  const options = [...languages].sort((a, b) => languageName(a).localeCompare(languageName(b), prefs.uiLang));
  const term = searchable(query.trim());
  const visible = glossaryItems.filter(({ tgtLang, definition, documentTitle }) =>
    (language === "all" || language === tgtLang) &&
    (!term || [definition.form, definition.lemma, definition.gloss, documentTitle]
      .some(value => value && searchable(value).includes(term)))
  );

  return (
    <div className={`${readingGrid.pageGutter} min-h-screen pb-12 font-ui`}>
      <div className={readingGrid.pageContent}>
        <header className={readingGrid.masthead}>
          <h1>{m.nav.review}</h1>
        </header>
        <div className="mb-8 flex flex-col items-start gap-1">
          <span className="font-folio text-xs text-muted-foreground">{m.browse.readingLanguage}</span>
          <LanguageOptions label={m.browse.readingLanguage} languages={["all", ...options]}
            selected={[language]} name={languageName} onToggle={setSelection}
            className="flex max-w-full flex-wrap [&>button]:px-3" />
        </div>
        <section aria-labelledby="vocabulary">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-strong pb-3">
            <h2 id="vocabulary" className="text-xl font-semibold tracking-tight">{m.library.glossary}</h2>
            <BookSearch query={query} onChange={setQuery} label={m.vocabulary.search} />
          </div>
          {loading || prefs.loading ? <p role="status" className="py-4">{m.library.loading}…</p>
            : error ? <div role="alert" className="flex items-center gap-3 py-4">
              {m.vocabulary.loadError}
              <button type="button" onClick={reload} className="underline">{m.reader.footer.retry}</button>
            </div>
            : visible.length ? <ul className="grid gap-3 pt-4 md:grid-cols-2 xl:grid-cols-3">{visible.map(item =>
              <VocabularyCard key={item.glossaryItemId} item={item} showLanguage={language === "all"} />
            )}</ul>
            : <div role="status" className="space-y-2 border-b border-border py-5 text-sm">
              <p>{glossaryItems.length ? m.vocabulary.noMatches : m.vocabulary.empty}</p>
              {glossaryItems.length
                ? <button type="button" className="underline" onClick={() => { setQuery(""); setSelection("all"); }}>{m.vocabulary.clearFilters}</button>
                : <Link className="underline" href="/library">{m.nav.library}</Link>}
            </div>}
        </section>
      </div>
    </div>
  );
}
