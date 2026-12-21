import { useEffect, useRef, useState, type TouchEvent } from "react";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { uiDirection } from "@/app/i18n/locales";
import { pageInput, pageNavigation } from "../../lib/pageNavigation";
import { ChevronLeft, ChevronRight } from "lucide-react";
import * as Slider from "@radix-ui/react-slider";
import { useMessages } from "@/app/hooks/useMessages";
import app from "./AppReader.module.css";

type PageActions = {
  pageNumber: number;
  pageCount: number;
  onPrevPage: () => void;
  onNextPage: () => void;
};

export function usePageSwipe({ pageNumber, pageCount, onPrevPage, onNextPage }: PageActions) {
  const { rtl } = pageNavigation(useUserPreferences().uiLang);
  const start = useRef<{ x: number; y: number; time: number } | null>(null);
  return {
    onTouchStart(event: TouchEvent) {
      start.current = null;
      const touch = event.touches[0];
      // The native navigation controller owns the screen edges. Don't take
      // gestures from text selection, inline definitions, zoom or form fields.
      if (event.touches.length !== 1 || touch.clientX < 32 || touch.clientX > window.innerWidth - 32 ||
          (event.target as Element).closest("button, a, input, footer, [data-annotation], [role=dialog]")) return;
      start.current = { x: touch.clientX, y: touch.clientY, time: event.timeStamp };
    },
    onTouchCancel() { start.current = null; },
    onTouchEnd(event: TouchEvent) {
      const origin = start.current;
      start.current = null;
      if (!origin || event.timeStamp - origin.time > 480 || window.getSelection()?.isCollapsed === false ||
          (window.visualViewport?.scale ?? 1) > 1) return;
      const touch = event.changedTouches[0];
      const dx = (touch.clientX - origin.x) * (rtl ? -1 : 1);
      if (Math.abs(dx) < 68 || Math.abs(touch.clientY - origin.y) > Math.abs(dx) / 3) return;
      if (dx < 0 && pageNumber < pageCount) onNextPage();
      if (dx > 0 && pageNumber > 1) onPrevPage();
    },
  };
}

export function AppPageTurns({ compact, pageNumber, pageCount, onPrevPage, onNextPage, onSelectPage }: PageActions & {
  compact?: boolean;
  onSelectPage: (index: number) => void;
}) {
  const dir = uiDirection(useUserPreferences().uiLang);
  const { general, helpPopover: { pageNav } } = useMessages().reader;
  // Page changes can trigger translation. Commit once when the user lets go.
  const [preview, setPreview] = useState<number | null>(null);
  const page = preview ?? pageNumber;
  const [expanded, setExpanded] = useState(false);
  const footer = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!compact || !expanded) return;
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !footer.current?.contains(event.target)) setExpanded(false);
    }
    document.addEventListener("pointerdown", dismiss, true);
    return () => document.removeEventListener("pointerdown", dismiss, true);
  }, [compact, expanded]);

  if (compact && !expanded) {
    if (pageCount < 2) return null;
    return (
      <button type="button" className={app.pageCounter} data-feedback
        aria-label={`${pageNav.header} · ${general.page} ${pageNumber} / ${pageCount}`}
        onClick={() => setExpanded(true)}>
        {pageNumber}
      </button>
    );
  }
  return (
    <footer dir={dir} ref={footer} data-compact={compact || undefined} className={app.progress}
      onKeyDown={event => { if (event.key === "Escape") setExpanded(false); }}>
      <button data-feedback aria-label={pageNav.prevPage} onClick={onPrevPage} disabled={pageNumber <= 1}><ChevronLeft className="rtl:rotate-180" /></button>
      <Slider.Root dir={dir} className={app.scrubber} min={1} max={Math.max(2, pageCount)}
        disabled={pageCount < 2} value={[Math.max(1, page)]}
        onValueChange={([value]) => setPreview(value)}
        onPointerCancel={() => setPreview(null)}
        onValueCommit={([value]) => {
          setPreview(null);
          if (value !== pageNumber) onSelectPage(value - 1);
        }}>
        <Slider.Track className={app.track}><Slider.Range /></Slider.Track>
        <Slider.Thumb className={app.thumb} aria-label={general.page} aria-valuetext={page + " / " + pageCount} />
      </Slider.Root>
      <span dir="ltr" className={app.folio}>
        <input type="text" inputMode="numeric" enterKeyHint="go" key={page} aria-label={general.page}
          size={Math.max(1, String(pageCount).length)} disabled={!pageCount} defaultValue={page}
          onFocus={event => event.currentTarget.select()}
          onKeyDown={event => {
            if (event.key === "Escape") event.currentTarget.value = String(pageNumber);
            if (["Escape", "Enter"].includes(event.key)) event.currentTarget.blur();
          }}
          onBlur={event => {
            const next = pageInput(event.currentTarget.value);
            event.currentTarget.value = String(pageNumber);
            if (Number.isInteger(next) && next >= 1 && next <= pageCount && next !== pageNumber) onSelectPage(next - 1);
          }} />
        <span>/</span>{pageCount}
      </span>
      <button data-feedback aria-label={pageNav.nextPage} onClick={onNextPage} disabled={pageNumber >= pageCount}><ChevronRight className="rtl:rotate-180" /></button>
    </footer>
  );
}
