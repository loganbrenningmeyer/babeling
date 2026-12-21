import { useState } from "react";
import type { messages } from "@/app/i18n/messages";

type AlphabeticalSortLabels = Pick<typeof messages.en.library,
  "alphabeticalAscending" | "alphabeticalDescending" | "flipAlphabeticalOrder">;

export type SortDirectionAction = { reversed: boolean; label: string; onClick: () => void };

export function useSortDirection(copy: AlphabeticalSortLabels, initialReversed = false) {
  const [reversed, setReversed] = useState(initialReversed);
  const direction: 1 | -1 = reversed ? -1 : 1;
  const order = reversed ? copy.alphabeticalDescending : copy.alphabeticalAscending;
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
