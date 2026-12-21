"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { DocumentActions } from "./DocumentActions";
import { DocumentFront } from "./DocumentFront";
import { DocumentBack } from "./DocumentBack";

import { LibraryDocument } from "../../types/document";
import { useRecentTranslations } from "../../hooks/useRecentTranslations";
import { getMostRecentTranslation } from "../../utils/translations";



export function DocumentFlipCard({
  document,
  onDocumentDeleted,
  onDocumentRenamed,
  onLatestLanguageChange,
}: {
  document: LibraryDocument,
  onLatestLanguageChange: (id: number, language: string | null) => void,
  onDocumentRenamed: (id: number, title: string) => void,
  onDocumentDeleted: (id: number) => void,
}) {
  const [flipped, setFlipped] = useState(false);

  const {
    translations,
    loading: translationsLoading,
    error: translationsError,
    removeTranslations,
    retry,
  } = useRecentTranslations({
    documentId: document.id,
  });

  // -------------------------
  // Determine most recently opened translation
  // -------------------------
  const recentTranslation = getMostRecentTranslation(translations);

  // Update library sorting from loaded translations / leave the summary alone during a failed load.
  const resumeLanguage = recentTranslation?.tgtLang ?? null;
  useEffect(() => {
    if (!translationsLoading && !translationsError && document.latestTgtLang !== resumeLanguage) {
      onLatestLanguageChange(document.id, resumeLanguage);
    }
  }, [document.id, document.latestTgtLang, resumeLanguage, translationsLoading, translationsError, onLatestLanguageChange]);

  return (
    <div
      className="relative grid min-w-0 w-full justify-self-stretch text-start sm:max-w-sm sm:justify-self-start"
    >
      <div role="button" tabIndex={0}
        onClick={() => setFlipped((v) => !v)}
        onKeyDown={(event) => {
          if (event.target === event.currentTarget && (event.key === "Enter" || event.key === " ")) {
            event.preventDefault();
            setFlipped((value) => !value);
          }
        }}
        className="relative grid min-h-[17.5rem] w-full [perspective:1400px]">
        <motion.div
          animate={{ rotateY: flipped ? -180 : 0 }}
          transition={{ duration: 0.45, ease: [0.2, 0.8, 0.2, 1] }}
          className="grid min-w-0 [transform-style:preserve-3d]"
        >
          {/* -------------------------
          * ( Front ): Document Info
          * ------------------------- */}
          <div inert={flipped} aria-hidden={flipped} className="grid min-w-0 [grid-area:1/1] [backface-visibility:hidden] cursor-pointer">
            <div className={`grid min-w-0 w-full ${flipped ? "" : "group/doc-front"}`}>
              <DocumentFront
                document={document}
                recentTranslation={recentTranslation}
                translationsLoading={translationsLoading}
              >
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
              </DocumentFront>
            </div>
          </div>
          {/* -------------------------
          * ( Back ): Translations Info
          * ------------------------- */}
          <div inert={!flipped} aria-hidden={!flipped} className="grid min-w-0 [grid-area:1/1] cursor-pointer [backface-visibility:hidden] [transform:rotateY(-180deg)]">
            <div className={`grid min-w-0 w-full ${!flipped ? "" : "group/doc-back"}`}>
              <DocumentBack 
                document={document}
                translations={translations}
                loading={translationsLoading}
                error={translationsError}
                retry={retry}
              />
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  )
}
