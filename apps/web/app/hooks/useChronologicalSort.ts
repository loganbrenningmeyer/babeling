import { useCallback } from "react";
import type { SortDirectionAction } from "./useSortDirection";

export function useChronologicalSort(newestLabel: string, oldestLabel: string, { reversed, onClick }: SortDirectionAction) {
  // Both callers already supply items newest first.
  const order = useCallback(function orderItems<Item>(items: Item[], dateFor: (item: Item) => string | null | undefined) {
    if (!reversed) return items;

    const timestamp = (item: Item) => {
      const time = Date.parse(dateFor(item) ?? "");
      return Number.isNaN(time) ? Infinity : time;
    };
    return [...items].sort((a, b) => timestamp(a) - timestamp(b));
  }, [reversed]);

  return {
    label: reversed ? oldestLabel : newestLabel,
    flip: {
      reversed,
      label: reversed ? newestLabel : oldestLabel,
      onClick,
    },
    order,
  };
}
