"use client";

import { useEffect, useRef } from "react";
import { AboutEdition } from "./AboutEdition";
import { X } from "lucide-react";
import { OriginalLanguageCode } from "@/app/components/OriginalLanguageCode";
import Image from "next/image";
import layout from "../Reader/ReaderLayout.module.css";
import styles from "./TOCSheet.module.css";

import type { LoadedSection } from "../../types/document";
import { getCurrentDisplaySectionId } from "../../lib/sections";

import type { UiLang, messages } from "@/app/i18n/messages";

type TOCMsgs = (typeof messages)[UiLang]["reader"];

export function TOCSheet({
  bookId,
  uiLang,
  open,
  sections,
  documentTitle,
  documentAuthor,
  originalLanguage,
  onClose,
  coverImageSrc,
  msgs,
  currentPageNumber,
  onSelectSection,
}: {
  bookId?: string | null;
  uiLang?: UiLang;
  open: boolean,
  sections: LoadedSection[],
  documentTitle: string | undefined,
  documentAuthor?: string | null,
  originalLanguage?: { code: string; label: string };
  onClose: () => void;
  coverImageSrc: string | null,
  msgs: TOCMsgs,
  currentPageNumber: number,
  onSelectSection: (section: LoadedSection) => void;
}) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (open) headingRef.current?.focus({ preventScroll: true });
  }, [open]);

  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const currentSectionRef = useRef<HTMLButtonElement | null>(null);
  const currentDisplaySectionId = getCurrentDisplaySectionId(currentPageNumber, sections);
  const parentIds = new Set(sections.map((section) => section.parentSectionId));

  useEffect(() => {
    if (!open) return;

    const frame = window.requestAnimationFrame(() => {
      const container = scrollContainerRef.current;
      const currentSection = currentSectionRef.current;

      if (!container || !currentSection) return;

      const containerRect = container.getBoundingClientRect();
      const currentSectionRect = currentSection.getBoundingClientRect();
      const nextScrollTop =
        container.scrollTop +
        (currentSectionRect.top - containerRect.top) -
        container.clientHeight / 2 +
        currentSectionRect.height / 2;

      container.scrollTo({
        top: Math.max(nextScrollTop, 0),
        behavior: "auto",
      });
    });

    return () => {
      window.cancelAnimationFrame(frame);
    };
  }, [open, currentDisplaySectionId]);

  return (
    <aside id="reader-contents" aria-label={msgs.toc.contents} inert={!open}
      className={`${layout.contentsRail} overflow-clip bg-background text-foreground`}>
      <div className="absolute inset-y-0 end-0 flex w-[var(--contents-width)] flex-col border-e border-border px-4 pt-4 font-sans">
        <header className="@container flex shrink-0 items-center justify-between border-t-[3px] border-index-blue pt-2">
          <h2 ref={headingRef} tabIndex={-1} className="font-sans text-[24px] leading-none font-medium tracking-[-0.06em] text-foreground tabular-nums">{msgs.toc.contents}</h2>
          <button type="button" title={msgs.toc.closeContents} aria-label={msgs.toc.closeContents}
            onClick={onClose} className={`${layout.underlineControl} ${layout.closeUnderline} relative grid size-8 shrink-0 cursor-pointer place-items-center text-foreground`}>
            <X aria-hidden="true" className="size-4" />
          </button>
        </header>

        <div ref={scrollContainerRef} className="min-h-0 flex-1 overflow-y-auto no-scrollbar pb-4">
          {documentTitle !== undefined && (
            <div data-toc-book="" className="my-5 flex items-stretch gap-3">
              {coverImageSrc && (
                <Image src={coverImageSrc} alt="" width={48} height={64} unoptimized className="h-16 w-12 shrink-0 self-start object-contain object-top" />
              )}
              <div className="flex min-w-0 flex-col wrap-anywhere">
                <p className="font-serif text-xl italic leading-[1.1]"><bdi>{documentTitle}</bdi></p>
                {documentAuthor && <p className="mt-1 text-xs text-muted-foreground"><bdi>{documentAuthor}</bdi></p>}
                {originalLanguage && <div className="mt-auto pt-1 text-[11px] leading-none"><OriginalLanguageCode {...originalLanguage} /></div>}
              </div>
            </div>
          )}

          {sections.length > 0 && (
            <ul className={styles.entries} role="list">
              {sections.map((section, index) => {
                const current = section.id === currentDisplaySectionId;
                const parent = parentIds.has(section.id);
                const startsGroup = index > 0 && section.depth === 0 &&
                  (parent || sections[index - 1].depth > 0);

                return (
                  <li key={section.id} data-group-start={startsGroup || undefined}>
                    <button
                      ref={current ? currentSectionRef : undefined}
                      type="button"
                      aria-current={current ? "location" : undefined}
                      data-indent-guide={section.depth >= 2 || undefined}
                      onClick={() => onSelectSection(section)}
                      className={`${styles.entry} text-start text-xs focus-visible:outline-offset-[-2px] ${parent || current ? "font-semibold" : ""}`}
                    >
                      <span
                        className="wrap-anywhere"
                        style={{ paddingInlineStart: `calc(${Math.min(section.depth, 5)} * var(--toc-indent))` }}
                      >
                        <bdi>{section.title}</bdi>
                      </span>
                      <span dir="ltr" className={`${styles.folio} type-metadata tabular-nums`}>
                        {section.firstPageNumber === section.lastPageNumber
                          ? section.firstPageNumber
                          : `${section.firstPageNumber}–${section.lastPageNumber}`}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        {bookId && <AboutEdition key={bookId} bookId={bookId} lang={uiLang ?? "en"} title={documentTitle} />}
      </div>
    </aside>
  );
}
