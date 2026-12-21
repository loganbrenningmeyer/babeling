"use client";

import { useRecentGlossaryItems } from "../library/feature/hooks/useRecentGlossaryItems";
import { deleteGlossaryItem, saveGlossaryItem } from "../documents/feature/api/glossaryItems";
import { VocabularyScreen } from "./VocabularyScreen";

export default function VocabularyPage() {
  const collection = useRecentGlossaryItems();
  return <VocabularyScreen {...collection} unsave={deleteGlossaryItem} restore={saveGlossaryItem} />;
}
