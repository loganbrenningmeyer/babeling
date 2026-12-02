"use client";

import { LibraryGlossaryItem } from "@/app/(protected)/library/feature/types/glossaryItem";
import { useMessages } from "@/app/hooks/useMessages";


/**************************
 * `SelectionCard()`
 * -- Placeholder for choosing a target word from a highlighted source sentence
 **************************/
export function SelectionCard({
  glossaryItem,
}: {
  glossaryItem: LibraryGlossaryItem,
}) {
  const m = useMessages();

  return (
    <div>
      
    </div>
  )
}
