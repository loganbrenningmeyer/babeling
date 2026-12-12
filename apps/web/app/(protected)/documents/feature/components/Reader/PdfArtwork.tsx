"use client";
import { useId, useEffect, useRef } from "react";
import type { Box, Layout } from "./PdfLayout";
import css from "./PdfLayout.module.css";

// The redacted raster still contains vector rules and equations. Its luminance
// supplies their ink coverage. Restore photograph/illustration pixels verbatim.
export function PdfArtwork({
  layout,
  viewBox,
  ready,
  selected,
}: {
  layout: Layout;
  viewBox: Box;
  ready: boolean;
  selected: number | null;
}) {
  const id = useId().replace(/:/g, "");
  const ref = useRef<HTMLDivElement>(null);
  const [x, y, right, bottom] = viewBox;
  useEffect(() => {
    const art = ref.current;
    const sheet = art?.parentElement;
    const page = sheet?.parentElement;
    if (!page || !ready || !art || !sheet || selected === null) return;
    const cell = sheet.querySelector<HTMLElement>(
      "[data-note][data-pdf-column]"
    );
    const card = page.querySelector<HTMLElement>("[data-pdf-definition]");
    if (!cell || !card) return;
    const pane = Number(cell.dataset.pdfColumn);
    const layer = art.firstElementChild as HTMLElement;
    const scroller = sheet.closest<HTMLElement>("[data-pdf-viewport]");
    const moved: HTMLElement[] = [];
    function clear() {
      for (const el of moved) {
        el.style.removeProperty(
          el.hasAttribute("data-hover-cluster") ? "top" : "translate"
        );
      }
      moved.length = 0;
    }
    function place() {
      if (!page || !sheet || !card || !cell) return;
      clear();
      const slot = cell.querySelector<HTMLElement>("[data-annotation]");
      if (!slot || !card.firstElementChild) return;
      // The card stays at reader size. Convert screen distances back to
      // sheet coordinates only for the artwork and text below the cut.
      const bounds = sheet.getBoundingClientRect();
      const scale = bounds.width / parseFloat(sheet.style.width);
      if (!scale) return;
      const viewport = scroller?.getBoundingClientRect() ?? bounds;
      const rotated = cell.hasAttribute("data-rotated");
      const cut =
        (rotated
          ? cell.getBoundingClientRect().bottom
          : slot.getBoundingClientRect().top) - bounds.top;
      card.style.left = viewport.left - bounds.left + "px";
      card.style.width = viewport.width + "px";
      card.style.top = cut + 5 + "px";
      const screenGap = Math.ceil(card.getBoundingClientRect().height) + 10;
      const gap = screenGap / scale;
      layer.style.setProperty("--cut", cut / scale + "px");
      layer.style.setProperty("--gap", gap + "px");
      page.style.paddingBottom = screenGap + "px";

      for (const region of sheet.querySelectorAll<HTMLElement>(
        `[data-pdf-column="${pane}"]`
      )) {
        if (region.inert) continue;
        const rect = region.getBoundingClientRect();
        if (region !== cell && rect.top >= bounds.top + cut - 1) {
          moved.push(region);
          continue;
        }
        if (rect.bottom <= bounds.top + cut - 1 && region !== cell) continue;
        for (const token of region.querySelectorAll<HTMLElement>(
          "[data-hover-cluster]"
        )) {
          const glyph = token.firstElementChild;
          if (!glyph) continue;
          const below =
            region === cell
              ? !rotated &&
                !!(
                  slot.compareDocumentPosition(token) &
                  Node.DOCUMENT_POSITION_FOLLOWING
                )
              : glyph.getBoundingClientRect().bottom > bounds.top + cut + 1;
          if (below) moved.push(token);
        }
      }
      // Apply offsets together after all line positions have been measured.
      for (const el of moved) {
        if (el.hasAttribute("data-hover-cluster")) el.style.top = gap + "px";
        else el.style.translate = "0 " + gap + "px";
      }
    }
    place();
    const sizes = new ResizeObserver(place);
    sizes.observe(card);
    sizes.observe(page);
    sizes.observe(cell);
    let scrollLeft = scroller?.scrollLeft;
    function pan() {
      if (scrollLeft !== scroller?.scrollLeft) {
        scrollLeft = scroller?.scrollLeft;
        place();
      }
    }
    scroller?.addEventListener("scroll", pan, { passive: true });
    // The inline reader moves its zero-height slot to the selected line after measuring.
    const changes = new MutationObserver(place);
    changes.observe(cell, { childList: true, subtree: true });
    return () => {
      scroller?.removeEventListener("scroll", pan);
      sizes.disconnect();
      changes.disconnect();
      clear();
      layer.style.removeProperty("--gap");
      layer.style.removeProperty("--cut");
      page.style.paddingBottom = "";
    };
  }, [layout, ready, selected, x, y, right, bottom]);
  return (
    <div ref={ref} className={css.art}>
      <div className={css.artPane} style={{ insetInline: 0 }} aria-hidden>
        {[false, true].map((lower) => (
          <svg
            key={String(lower)}
            className={lower ? css.lower : css.upper}
            viewBox={`${x} ${y} ${right - x} ${bottom - y}`}
            preserveAspectRatio="none"
          >
            {!lower && (
              <defs>
                <image
                  id={id + "-page"}
                  href={layout.background ?? layout.original}
                  width={layout.width}
                  height={layout.height}
                  preserveAspectRatio="none"
                />
                <filter id={id + "-ink"} colorInterpolationFilters="sRGB">
                  <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  -.2126 -.7152 -.0722 0 1" />
                </filter>
                <mask id={id + "-mask"}>
                  <use href={"#" + id + "-page"} filter={`url(#${id}-ink)`} />
                </mask>
                <filter id={id + "-chroma"} colorInterpolationFilters="sRGB">
                  <feColorMatrix type="saturate" values="0" result="gray" />
                  <feBlend in="SourceGraphic" in2="gray" mode="difference" />
                  <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  4 4 4 0 0" />
                </filter>
                <mask id={id + "-color"}>
                  <use
                    href={"#" + id + "-page"}
                    filter={`url(#${id}-chroma)`}
                  />
                </mask>
                <clipPath id={id + "-images"}>
                  {layout.regions
                    .filter((r) => r.kind === "image")
                    .map(({ box: [x, y, r, b] }, j) => (
                      <rect key={j} x={x} y={y} width={r - x} height={b - y} />
                    ))}
                </clipPath>
              </defs>
            )}

            <rect
              width={layout.width}
              height={layout.height}
              fill="var(--foreground)"
              mask={`url(#${id}-mask)`}
            />
            <use href={"#" + id + "-page"} mask={`url(#${id}-color)`} />
            <use href={"#" + id + "-page"} clipPath={`url(#${id}-images)`} />
          </svg>
        ))}
      </div>
    </div>
  );
}
