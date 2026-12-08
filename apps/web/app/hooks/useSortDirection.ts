import { useState } from "react";
import type { messages } from "@/app/i18n/messages";

type AlphabeticalSortLabels = Pick<typeof messages.en.library,
  "alphabeticalAscending" | "alphabeticalDescending" | "flipAlphabeticalOrder">;

export type SortDirectionAction = { reversed: boolean; label: string; onClick: () => void };

export function useSortDirection(copy: AlphabeticalSortLabels) {
  const [reversed, setReversed] = useState(false);
  const direction: 1 | -1 = reversed ? -1 : 1;
  const order = reversed ? "Z→A" : "A→Z";
  const nextOrder = reversed ? copy.alphabeticalAscending : copy.alphabeticalDescending;

  return {
    direction,
    label: (field: string) => `${field} (${order})`,
    flip: {
      reversed,
      label: copy.flipAlphabeticalOrder.replace("{direction}", nextOrder),
      onClick: () => setReversed(value => !value),
    },
  };
}
