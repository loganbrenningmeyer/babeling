"use client";

import { useMemo, useState } from "react";

import { Clock, RotateCw } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { RadialProgress } from "@/app/components/RadialProgress";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import { AddTranslationMenu } from "./AddTranslationMenu";
import { ContinueInButton } from "./ContinueInButton";

import { LibraryDocument } from "../../types/document";
import { LibraryTranslation } from "../../types/translation";

import { formatRelativeTime } from "@/lib/string";
import { compareLanguages } from "@/types/languageOrder";
import { getLangColors, importLanguages } from "@/lib/langs";
import { useMessages } from "@/app/hooks/useMessages";

const tabShape = "inline-flex h-8 w-14 flex-none items-center justify-center rounded-t-md rounded-b-none border-x border-t border-b-0 border-border/50";

export function DocumentBack({
  document,
  translations,
  loading,
  error,
  retry,
}: {
  document: LibraryDocument,
  translations: LibraryTranslation[],
  loading: boolean,
  error: string | null,
  retry: () => void,
}) {
  const m = useMessages();
  const choices = importLanguages(document.catalogBookId ? undefined : document.sourceKind, document.srcLang);
  const availableLanguages = choices.filter((lang) =>
    lang !== document.srcLang && !translations.some((translation) => translation.tgtLang === lang)
  );
  // Keep the most recently opened tab active without moving its position.
  const sortedTranslations = useMemo(() => [...translations].sort(
    (a, b) => compareLanguages(a.tgtLang, b.tgtLang)
  ), [translations]);
  const latest = translations.reduce((current, next) =>
    Date.parse(next.lastOpenedAt ?? "") > (Date.parse(current.lastOpenedAt ?? "") || 0) ? next : current,
    translations[0]);

  const [selectedLanguage, setSelectedLanguage] = useState<string | null>(null);
  const activeTab = sortedTranslations.find((t) => t.tgtLang === selectedLanguage)?.tgtLang
    ?? latest?.tgtLang ?? "";

  return (
    <Card className="min-w-0 w-full rounded-xl border bg-card p-5 shadow-sm">
      <CardContent className="p-0 flex flex-1 flex-col">
        {/* -------------------------
        //* Document Title
        //* ------------------------- */}
        <div 
          className="
            inline-flex items-center justify-between 
            gap-3 mb-3
          "
        >
          <h2 className="text-md font-serif font-semibold leading-tight line-clamp-2">
            {document.title}
          </h2>

          <div
            className="
              inline-flex gap-1 items-center 
              text-xs text-muted-foreground
              text-muted-foreground
              opacity-0 group-hover/doc-back:opacity-60
              transition-opacity duration-150
              cursor-pointer select-none
            "
          >
            {m.library.back}
            <RotateCw 
              className="
                h-4 w-4
                transition-transform duration-300 ease-out
                group-hover/doc-back:rotate-180
              "
            />
          </div>
        </div>
        {/* -------------------------
        //* Translations Tabs
        //* ------------------------- */}
        <Tabs 
          value={activeTab} 
          onValueChange={setSelectedLanguage}
          className="w-full flex-1 flex flex-col"
        >
          <div className="flex w-full flex-wrap items-end gap-0.5 border-b border-border">
            {sortedTranslations.length > 0 && <TabsList
              className="
                !inline-flex !w-fit max-w-full flex-wrap
                !justify-start !items-end
                !bg-transparent !p-0 !rounded-none !h-auto
                gap-0.5
              "
            >
              {sortedTranslations.map((t) => (
                <TabsTrigger
                  key={t.tgtLang}
                  value={t.tgtLang}
                  className={`${tabShape} group/tab relative cursor-pointer bg-transparent
                    data-[state=active]:!bg-card data-[state=active]:!border-border
                    data-[state=active]:shadow-none`}
                  onClick={(e) => e.stopPropagation()}
                >
                  <div
                    className="
                      opacity-30
                      transition-opacity
                      group-data-[state=active]/tab:opacity-100
                    "
                  >
                    <h3 className={`${getLangColors(t.tgtLang).text} font-bold font-sans`}>
                      {t.tgtLang.toUpperCase()}
                    </h3>
                  </div>
                </TabsTrigger>
              ))}
            </TabsList>}
            {!loading && !error && availableLanguages.length > 0 && (
              <AddTranslationMenu documentId={document.id} languages={availableLanguages} triggerClassName={tabShape} />
            )}
          </div>

          {error ? <p role="alert">{m.library.translationsLoadFailed}{" "}
            <button type="button" className="underline" onClick={e => { e.stopPropagation(); retry(); }}>{m.reader.footer.retry}</button></p> : sortedTranslations.length === 0 && (
            <p>{loading ? m.library.loading : m.library.noTranslationsYet}</p>
          )}

          {sortedTranslations.map((t) => (
            <TabsContent 
              key={t.tgtLang}
              value={t.tgtLang}
              className="flex flex-1 flex-col gap-2"
            >
              {/* -------------------------
              //* Reading Progress
              //* ------------------------- */}
              <div className="flex items-center gap-2">
                <RadialProgress 
                  value={t.completionPercent} 
                  size={40} 
                  strokeWidth={3} 
                  strokeColor={getLangColors(t.tgtLang).stroke}
                />  

                <div className="flex-1 min-w-0">
                  <div className="flex items-baseline gap-2">
                    <div>
                      <h3 className="font-sans text-xs text-muted-foreground tracking-wider">
                        {m.library.progress.toUpperCase()}
                      </h3>
                      <div>
                        <span className="text-md font-serif font-semibold">{m.library.pageAbbrev} {t.folio ?? t.currentPageNumber}</span>
                        <span className="text-xs font-serif font-normal"> {m.library.of} {document.totalPages}</span>
                      </div>
                    </div>
                  </div>
                  <Progress 
                    value={t.completionPercent} 
                    className="h-1 w-full"
                    indicatorClassName={getLangColors(t.tgtLang).progress}
                  />
                </div>
              </div>

              <div className="mt-auto flex flex-col gap-2">
                <Separator />

                <div className="border border-border bg-subtle p-2">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-3 text-[11px] font-medium tracking-wide text-muted-foreground/80">
                      <span className="rounded-xs border border-border px-2">
                        {m.library.pageAbbrev} {t.folio ?? t.currentPageNumber}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Clock size={12} />
                        {formatRelativeTime(t.lastOpenedAt)}
                      </span>
                    </div>

                    <div className="flex w-full">
                      <ContinueInButton
                        document={document}
                        translation={t}
                        className="w-full rounded-none"
                        loading={false}
                      />
                    </div>
                  </div>
                </div>
              </div>
            </TabsContent>
          ))}
        </Tabs>
      </CardContent>
    </Card>
  )
}
