"use client";

import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { OriginalLanguageCode } from "@/app/components/OriginalLanguageCode";
import Image from "next/image";
import layout from "../Reader/ReaderLayout.module.css";

import { LoadedSection } from "../../types/document"
import {
  getCurrentDisplaySectionId,
  getCurrentDisplaySectionIds,
} from "../../lib/sections";

import type { UiLang, messages } from "@/app/i18n/messages";

type TOCMsgs = (typeof messages)[UiLang]["reader"];


function isCurrentSection(
  currentSectionIds: Set<number>,
  section: LoadedSection,
): boolean {
  return currentSectionIds.has(section.id);
}

export function TOCSheet({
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
  // Highlight every containing section / use one current row as the scroll target.
  const currentDisplaySectionId = getCurrentDisplaySectionId(currentPageNumber, sections);
  const currentSectionIds = getCurrentDisplaySectionIds(currentPageNumber, sections);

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
      <div className="absolute inset-y-0 right-0 flex w-[var(--contents-width)] flex-col border-r border-border px-4 pt-4 font-ui">
        <header className="@container flex shrink-0 items-center justify-between border-t-[3px] border-index-blue pt-2">
          <h2 ref={headingRef} tabIndex={-1} className="font-ui text-[24px] leading-none font-medium tracking-[-0.06em] text-foreground tabular-nums">{msgs.toc.contents}</h2>
          <button type="button" title={msgs.toc.closeContents} aria-label={msgs.toc.closeContents}
            onClick={onClose} className={`${layout.underlineControl} ${layout.contentsClose} relative grid size-8 shrink-0 cursor-pointer place-items-center text-foreground`}>
            <X aria-hidden="true" className="size-4" />
          </button>
        </header>

        <div ref={scrollContainerRef} className="min-h-0 flex-1 overflow-y-auto no-scrollbar pb-4">
          {documentTitle !== undefined && (
            <div data-toc-book="" className="my-5 flex items-stretch gap-3">
              {coverImageSrc && (
                <Image src={coverImageSrc} alt="" width={48} height={64} unoptimized className="h-16 w-12 shrink-0 self-end object-contain object-bottom" />
              )}
              <div className="flex min-w-0 flex-col wrap-anywhere">
                <p className="font-reading text-xl italic leading-[1.1]">{documentTitle}</p>
                {documentAuthor && <p className="mt-1 text-xs text-muted-foreground">{documentAuthor}</p>}
                {originalLanguage && <div className="mt-auto pt-1 text-[11px] leading-none"><OriginalLanguageCode {...originalLanguage} /></div>}
              </div>
            </div>
          )}

          {sections.map((section) => {
            const current = section.id === currentDisplaySectionId;
            return (
              <button
                key={section.id}
                ref={current ? currentSectionRef : undefined}
                aria-current={current ? "location" : undefined}
                onClick={() => onSelectSection(section)}
                className={`grid w-full cursor-pointer grid-cols-[auto_minmax(0,1fr)] items-baseline gap-2 border-t border-border px-1 py-2.5 text-left text-xs hover:bg-muted focus-visible:outline-offset-[-2px] ${isCurrentSection(currentSectionIds, section) ? "bg-index-blue/5 font-semibold text-index-blue" : ""}`}
                style={{ paddingInlineStart: `${4 + Math.min(section.depth, 5) * 8}px` }}
              >
                <span className="font-folio text-[11px] tabular-nums">
                  {section.firstPageNumber === section.lastPageNumber
                    ? section.firstPageNumber
                    : `${section.firstPageNumber}–${section.lastPageNumber}`}
                </span>
                <span className="wrap-anywhere">{section.title}</span>
              </button>
            );
          })}
        </div>
      </div>
    </aside>
  );
}
