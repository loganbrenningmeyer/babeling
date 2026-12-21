"use client";

import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { motion, AnimatePresence } from "framer-motion";

import { GlossaryItemFront } from "./GlossaryItemFront";
import { GlossaryItemBack } from "./GlossaryItemBack";

import { LibraryGlossaryItem } from "../../types/glossaryItem";
import type { LangLabels } from "@/app/i18n/messages";
import { useMessages } from "@/app/hooks/useMessages";


export function GlossaryItemFlipCard({
  glossaryItem,
  langLabels,
}: {
  glossaryItem: LibraryGlossaryItem,
  langLabels: LangLabels,
}) {
  const m = useMessages();
  const [open, setOpen] = useState(false);
  const [closing, setClosing] = useState(false);

  const openCard = useCallback(() => {
    setOpen(true);
  }, []);

  const closeCard = useCallback(() => {
    if (closing) return;
    setClosing(true);
    setOpen(false);
  }, [closing]);

  {/* -------------------------
  * Close Card on [esc]
  * ------------------------- */}
  useEffect(() => {
    if (!open) return;
    
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && !e.defaultPrevented) {
        closeCard();
      }
    }

    window.addEventListener("keydown", handleKeyDown);

    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    }
  }, [open, closeCard]);

  {/* Unique layoutId for each GlossaryItem card */}
  // Share a layout ID between the tile and its expanded overlay.
  const layoutId = `glossary-${glossaryItem.glossaryItemId}`;
  
  return (
    <>
      {/* -------------------------
      //* ( Front - Grid ): Definition Info
      //* ------------------------- */}
      <motion.div
        layoutId={layoutId}
        layout
        animate={{ opacity: open ? 0 : 1 }}
        onLayoutAnimationComplete={() => {
          if (!open) setClosing(false);
        }}
        transition={{
          layout: { duration: 0.45, ease: [0.2, 0.8, 0.2, 1] },
          opacity: { duration: 0 },
        }}
        className={
          `relative w-full text-start [perspective:800px] ${
            open || closing ? "z-[60]" : "z-0"
          }`
        }
      >
        <button
          type="button"
          onClick={openCard}
          className="group/gloss-front relative block min-h-40 w-full text-start sm:aspect-[3/2] sm:min-h-0"
        >
          <GlossaryItemFront glossaryItem={glossaryItem} />
        </button>
      </motion.div>

      {/* -------------------------
      //* ( Back - Popout ): Usage Info
      //* ------------------------- */}
      {typeof window !== "undefined" &&
        createPortal(
          <>
            <AnimatePresence>
              {open && (
                <motion.button
                  type="button"
                  aria-label={m.library.close}
                  className="fixed inset-0 z-50 bg-black/30 backdrop-blur-[2px]"
                  onClick={closeCard}
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  exit={{ opacity: 0 }}
                />
              )}
            </AnimatePresence>

            <AnimatePresence>
              {open && (
                <div className="fixed inset-0 z-50 grid place-items-center p-4 pointer-events-none">
                  <motion.div
                    layoutId={layoutId}
                    transition={{ 
                      layout: { duration: 0.45, ease: [0.2, 0.8, 0.2, 1] },
                      opacity: { duration: 0 },
                    }}
                    className="
                      group/gloss-back relative
                      h-[min(32rem,calc(100dvh-2rem))] w-full max-w-3xl
                      sm:aspect-[3/2] sm:h-auto sm:max-h-[calc(100dvh-2rem)]
                      drop-shadow-2xl
                      cursor-default pointer-events-auto
                      [perspective:800px]
                    "
                  >
                    <GlossaryItemBack glossaryItem={glossaryItem} langLabels={langLabels} onClose={closeCard} />
                  </motion.div>
                </div>
              )}
            </AnimatePresence>
          </>,
          document.body
        )}
    </>
  )
}
