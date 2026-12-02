"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { DocumentActions } from "./DocumentActions";
import { DocumentFront } from "./DocumentFront";
import { DocumentBack } from "./DocumentBack";

import { LibraryDocument } from "../../types/document";
import { useRecentTranslations } from "../../hooks/useRecentTranslations";
import { getMostRecentTranslation } from "../../utils/translations";

import type { LangLabels } from "@/app/i18n/messages";


export function DocumentFlipCard({
  document,
  langLabels,
  onDocumentDeleted,
  onDocumentRenamed,
}: {
  document: LibraryDocument,
  langLabels: LangLabels,
  onDocumentRenamed: (id: number, title: string) => void,
  onDocumentDeleted: (id: number) => void,
}) {
  const [flipped, setFlipped] = useState(false);

  const {
    translations,
    loading: translationsLoading,
    error: translationsError,
    removeTranslations,
  } = useRecentTranslations({
    documentId: document.id,
  });

  // -------------------------
  // Determine most recently opened translation
  // -------------------------
  const recentTranslation = getMostRecentTranslation(translations);

  return (
    <div
      className="relative w-full justify-self-stretch text-left sm:max-w-sm sm:justify-self-start"
    >
      <div role="button" tabIndex={0}
        onClick={() => setFlipped((v) => !v)}
        onKeyDown={(event) => {
          if (event.target === event.currentTarget && (event.key === "Enter" || event.key === " ")) {
            event.preventDefault();
            setFlipped((value) => !value);
          }
        }}
        className="relative min-h-[17.5rem] w-full [perspective:1400px] sm:aspect-[5/4] sm:min-h-0">
        <motion.div
          animate={{ rotateY: flipped ? -180 : 0 }}
          transition={{ duration: 0.45, ease: [0.2, 0.8, 0.2, 1] }}
          className="absolute inset-0 [transform-style:preserve-3d]"
        >
          {/* -------------------------
          * ( Front ): Document Info
          * ------------------------- */}
          <div inert={flipped} aria-hidden={flipped} className="absolute inset-0 [backface-visibility:hidden] cursor-pointer">
            <div className={`h-full w-full ${flipped ? "" : "group/doc-front"}`}>
              <DocumentActions
                document={document}
                onRenamed={(title) => onDocumentRenamed(document.id, title)}
                translations={translations}
                loading={translationsLoading}
                error={translationsError}
                onDeleted={(tgtLang) => {
                  void removeTranslations(tgtLang);
                  if (tgtLang === undefined) onDocumentDeleted(document.id);
                }}
              />
              <DocumentFront 
                document={document}
                recentTranslation={recentTranslation}
                translationsLoading={translationsLoading}
                langLabels={langLabels}
              />
            </div>
          </div>
          {/* -------------------------
          * ( Back ): Translations Info
          * ------------------------- */}
          <div inert={!flipped} aria-hidden={!flipped} className="absolute inset-0 cursor-pointer [backface-visibility:hidden] [transform:rotateY(-180deg)]">
            <div className={`h-full w-full ${!flipped ? "" : "group/doc-back"}`}>
              <DocumentBack 
                document={document}
                translations={translations}
                langLabels={langLabels}
                loading={translationsLoading}
                error={translationsError}
              />
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  )
}
