"use client";

import { useRecentGlossaryItems } from "../library/feature/hooks/useRecentGlossaryItems";
import { VocabularyScreen } from "./VocabularyScreen";

export default function VocabularyPage() {
  const collection = useRecentGlossaryItems();
  return <VocabularyScreen {...collection} />;
}
