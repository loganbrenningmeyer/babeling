import { useEffect, useState } from "react";
import { getPageTranslation } from "../../documents/feature/api/pageTranslations";
import { recoverPartners } from "./recoverPartners";
import type { LibraryGlossaryItem } from "../../library/feature/types/glossaryItem";

// Older bookmarks only stored the clicked word. Read the cached page on demand,
// without requesting a new translation or changing the saved review answer.
export function useVocabularyPartners(item?: LibraryGlossaryItem) {
  const [resolved, setResolved] = useState<{ item: LibraryGlossaryItem; ids: number[] }>();
  const saved = item?.definition.contextAlignment.sentence.tgt.partnerLocalWordIds;
  useEffect(() => {
    if (!item || saved || !item.definition.pageId || !item.documentOriginalLang) return;
    const swapped = item.documentOriginalLang === item.tgtLang;
    let active = true;
    getPageTranslation({
      documentPageId: item.definition.pageId,
      srcLang: swapped ? item.tgtLang : item.srcLang,
      tgtLang: swapped ? item.srcLang : item.tgtLang,
      onPending: async previous => previous,
    }).then(page => {
      if (!active || !page?.alignmentData) return;
      const ids = recoverPartners(item.definition, page.alignmentData, swapped);
      if (ids.length) setResolved({ item, ids });
    }).catch(() => {
      // The original page can be unavailable. Keep the saved highlights.
    });
    return () => { active = false; };
  }, [item, saved]);
  return saved ?? (resolved && resolved.item === item ? resolved.ids : undefined);
}
