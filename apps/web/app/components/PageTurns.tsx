import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { pageNavigation, pageInput } from "@/app/(protected)/documents/feature/lib/pageNavigation";
import type { CSSProperties } from "react";
import { MoveLeft, MoveRight } from "lucide-react";
import layout from "@/app/(protected)/documents/feature/components/Reader/ReaderLayout.module.css";

export function PageTurns({
  pageNumber,
  pageCount,
  pageLabel,
  prevLabel,
  nextLabel,
  disabled,
  shortcuts,
  onPrevPage,
  onNextPage,
  onSelectPage,
}: {
  pageNumber: number;
  pageCount: number;
  pageLabel: string;
  prevLabel: string;
  nextLabel: string;
  disabled?: boolean;
  shortcuts?: boolean;
  onPrevPage: () => void;
  onNextPage: () => void;
  onSelectPage: (page: number) => void;
}) {
  const { rtl, prevKey, nextKey, prevArrow, nextArrow } = pageNavigation(useUserPreferences().uiLang);
  return (
    <div dir={rtl ? "rtl" : "ltr"} className="flex items-center gap-0.5">
      <button
        type="button"
        aria-label={prevLabel}
        onClick={onPrevPage}
        title={shortcuts ? `${prevLabel} (Ctrl / ⌘ + ${prevArrow})` : prevLabel}
        aria-keyshortcuts={
          shortcuts ? `Control+${prevKey} Meta+${prevKey}` : undefined
        }
        disabled={disabled || pageNumber <= 1}
        className={`${layout.underlineControl} relative grid size-8 cursor-pointer place-items-center disabled:pointer-events-none disabled:opacity-35`}
      >
        <MoveLeft aria-hidden="true" className="size-5 rtl:rotate-180" strokeWidth={1.5} />
      </button>
      <div
        dir="ltr"
        className="
        grid grid-cols-[1fr_auto_1fr] 
        items-center gap-1 tabular-nums
        font-mono text-[13px]
      "
      >
        <input
          key={pageNumber}
          type="text"
          inputMode="numeric"
          autoComplete="off"
          aria-label={`${pageLabel} (1–${pageCount})`}
          defaultValue={pageNumber}
          disabled={disabled || pageCount === 0}
          style={
            {
              "--page-width": `${String(pageNumber).length}ch`,
              "--total-width": `${String(pageCount).length}ch`,
            } as CSSProperties
          }
          className={`${layout.pageNumber} h-6 justify-self-end bg-transparent px-1 text-center outline-none enabled:hover:bg-muted focus-visible:ring-1 focus-visible:ring-ring`}
          onFocus={(event) => event.currentTarget.select()}
          onBlur={(event) => {
            const input = event.currentTarget;
            const nextPage = pageInput(input.value);
            input.value = String(pageNumber);
            if (
              nextPage >= 1 &&
              nextPage <= pageCount &&
              nextPage !== pageNumber
            ) {
              onSelectPage(nextPage);
            }
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              event.currentTarget.blur();
            } else if (event.key === "Escape") {
              event.preventDefault();
              event.currentTarget.value = String(pageNumber);
              event.currentTarget.blur();
            }
          }}
        />
        <span aria-hidden="true" className="text-muted-foreground">
          /
        </span>
        <span aria-hidden="true" className="justify-self-start px-1">
          {pageCount}
        </span>
      </div>
      <button
        type="button"
        aria-label={nextLabel}
        onClick={onNextPage}
        title={shortcuts ? `${nextLabel} (Ctrl / ⌘ + ${nextArrow})` : nextLabel}
        aria-keyshortcuts={
          shortcuts ? `Control+${nextKey} Meta+${nextKey}` : undefined
        }
        disabled={disabled || pageNumber >= pageCount}
        className={`${layout.underlineControl} relative grid size-8 cursor-pointer place-items-center disabled:pointer-events-none disabled:opacity-35`}
      >
        <MoveRight aria-hidden="true" className="size-5 rtl:rotate-180" strokeWidth={1.5} />
      </button>
    </div>
  );
}
