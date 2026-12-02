"use client";

import type { ReactNode } from "react";
import Image from "next/image";
import { BookText, Clock } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";

import { ContinueInButton } from "./ContinueInButton";
import { LangBadge } from "@/app/components/LangBadge";

import { LibraryDocument } from "../../types/document";
import { LibraryTranslation } from "../../types/translation";
import { LANG_COLOR_BY_CODE } from "@/types/langs";

import { formatRelativeTime, truncate } from "@/lib/string";

import { toUiLang } from "@/app/i18n/messages";
import { useMessages } from "@/app/hooks/useMessages";


export function DocumentFront({
  children,
  document,
  recentTranslation,
  translationsLoading,
}: {
  children: ReactNode,
  document: LibraryDocument,
  recentTranslation: LibraryTranslation | null,
  translationsLoading: boolean,
}) {
  const m = useMessages();
  const srcLangColors = LANG_COLOR_BY_CODE[toUiLang(document.srcLang)];
  const srcAccent = srcLangColors.accent;
  const srcHoverBorder = srcLangColors.hoverBorder;

  // -------------------------
  // Get cover image from database
  // -- /api/documents/[documentId]/images/[coverImageId]
  // -------------------------
  const coverImageSrc = document.coverImageId
    ? `/api/documents/${document.id}/images/${document.coverImageId}`
    : null;

  // Preview the last-read translation when available / fall back to the original passage.
  const sampleText = truncate(recentTranslation ? recentTranslation.tgtText : document.srcText, 100);
  const sampleMetaLabel = recentTranslation
    ? `${m.library.pageAbbrev} ${recentTranslation.currentPageNumber}`
    : `${document.totalPages} ${m.library.pages}`;
  const sampleTime = recentTranslation
    ? formatRelativeTime(recentTranslation.lastOpenedAt)
    : document.lastOpenedAt
      ? formatRelativeTime(document.lastOpenedAt)
      : null;

  {/* -------------------------
  * ( Front ): Document Info
  * ------------------------- */}
  return (
    <Card 
      className={`
        relative w-full overflow-hidden

        rounded-xl border bg-card p-3 shadow-sm sm:p-5
        
        transform-gpu will-change-transform
        transition duration-200 ease-out
        
        group-hover/doc-front:-translate-y-1
        ${srcHoverBorder}
        group-hover/doc-front:shadow-md
        group-focus-visible/doc-front:shadow-md
      `}
    >
      {children}
      {/* Source Language Accent Strip */}
      <div className={`absolute inset-y-0 left-0 w-1.5 ${srcAccent}`} />
      <CardContent className="flex flex-1 flex-col gap-3 p-0 sm:gap-4">
        {/* -------------------------
        * Title + Source Language Badge
        * ------------------------- */}
        <div className="flex min-h-20 gap-2 pr-8 sm:min-h-[5.25rem] sm:gap-3">
          {/* -------------------------
          * Cover Image
          * ------------------------- */}
          <div className="relative flex w-10 shrink-0 items-center justify-center self-stretch overflow-hidden rounded-md border border-border/60 bg-muted/40 text-muted-foreground/70 shadow-sm sm:w-12">
            {coverImageSrc ? (
              <Image
                src={coverImageSrc}
                alt={document.title ? `${document.title} cover` : m.library.documentCover}
                fill
                unoptimized
                className="object-cover"
              />
            ) : (
              <BookText aria-hidden="true" className="h-5 w-5 sm:h-6 sm:w-6" />
            )}
          </div>
          {/* -------------------------
          * Title / Author
          * ------------------------- */}
          <div className="flex min-w-0 flex-col">
            <h2 className="line-clamp-2 font-reading text-sm font-semibold leading-tight sm:text-md">
              {document.title}
            </h2>
            <h3 className="line-clamp-1 font-ui text-[11px] text-muted-foreground sm:text-xs">
              {document.author}
            </h3>
            <LangBadge lang={document.srcLang} className="mt-auto w-fit border-current pt-1 text-[10px] dark:border-current" />
          </div>
        </div>

        <Separator />

        <div className="mt-auto flex flex-1 flex-col">
          {/* -------------------------
          * Continue Recent Translation Info
          * ------------------------- */}
          <div className="flex flex-1 flex-col gap-2 border border-border/60 bg-subtle p-2">
            <div className="flex items-center justify-between gap-2 text-[10px] font-medium tracking-wide text-muted-foreground/80 sm:gap-3 sm:text-[11px]">
              {/* -------------------------
              * Page Number / Last Opened Time
              * ------------------------- */}
              <span className="shrink-0 whitespace-nowrap border border-border px-2">
                {sampleMetaLabel}
              </span>
              {sampleTime ? (
                <span className="inline-flex min-w-0 items-center gap-1">
                  <Clock size={12} className="shrink-0" />
                  <span className="truncate">{sampleTime}</span>
                </span>
              ) : null}
            </div>
            {/* -------------------------
            * Sample Text
            * ------------------------- */}
            <p
              className="
                min-w-0 min-h-[2lh]
                font-reading text-[11px] italic sm:text-xs
                text-muted-foreground leading-relaxed 
                line-clamp-2
              "
            >
              {sampleText}…
            </p>
            {/* -------------------------
            * Resume Translation Button
            * ------------------------- */}
            <Separator className="mt-auto" />

            <div className="flex w-full">
              <ContinueInButton
                document={document}
                translation={recentTranslation}
                className="w-full min-w-0 rounded-none px-2 text-xs [&>div]:min-w-0 [&>div>span]:truncate sm:px-3 sm:text-sm"
                loading={translationsLoading}
              />
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}
