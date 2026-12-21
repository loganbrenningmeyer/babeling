"use client";
import {
  createContext,
  useContext,
  useLayoutEffect,
  useRef,
  useState,
  useId,
  useMemo,
  type ReactNode,
  type CSSProperties,
} from "react";
import type { EpubRun } from "@/app/(protected)/documents/feature/types/document";
import { createPortal } from "react-dom";
import css from "./PdfLayout.module.css";
export type Box = [number, number, number, number];
export type Region =
  | { kind: "image" | "formula" | "table"; box: Box }
  | {
      kind: "text";
      box: Box;
      text: string;
      size: number;
      color: string;
      serif: boolean;
      bold: boolean;
      italic: boolean;
      runs: EpubRun[];
      captionBox?: Box;
      titleBox?: Box;
      panelLabel?: boolean;
      frame?: [number, number, number, number, number];
    };
export type Layout = {
  version: number;
  count: number;
  width: number;
  height: number;
  original: string;
  background: string | null;
  contentBox?: Box | null;
  formulas: Record<
    string,
    { box: Box; alt: string; em: number; descent: number }
  >;
  regions: Region[];
};

export const PdfContext = createContext<{
  layout: Layout;
  positioned: boolean;
  zoom: number;
  trimMargins?: boolean;
} | null>(null);

export function pdfViewBox(layout: Layout, trimMargins = true): Box {
  return (trimMargins && layout.contentBox) || [0, 0, layout.width, layout.height];
}

// Fit text in a stable coordinate system with enough precision for small
// labels. Only the outer page participates in the animated reader grid.
const pixelsPerPoint = 2;

export function PdfSheet({ viewBox, zoom, sheetRef, mount, children }: {
  viewBox: Box;
  zoom: number;
  sheetRef: (node: HTMLDivElement | null) => void;
  mount?: (node: HTMLDivElement | null) => void;
  children: ReactNode;
}) {
  const page = useRef<HTMLDivElement>(null);
  const width = (viewBox[2] - viewBox[0]) * pixelsPerPoint;
  const height = (viewBox[3] - viewBox[1]) * pixelsPerPoint;

  useLayoutEffect(() => {
    const frame = page.current!;
    const sheet = frame.firstElementChild as HTMLElement;
    const resize = (size: number) => {
      sheet.style.transform = `scale(${size / width})`;
    };
    resize(frame.getBoundingClientRect().width);
    const observer = new ResizeObserver(([entry]) => resize(entry.contentRect.width));
    observer.observe(frame);
    return () => observer.disconnect();
  }, [width]);

  return (
    <div ref={page} className={css.page} style={{ width: zoom + "%", aspectRatio: `${width}/${height}` }}>
      <div ref={sheetRef} className={css.sheet} style={{ width, height }}>
        {children}
      </div>
      {mount && <div ref={mount} data-pdf-definition className={css.definition} />}
    </div>
  );
}

export function PdfCrop({
  layout,
  box,
  alt,
  style,
  equation = false,
}: {
  layout: Layout;
  box: Box;
  alt: string;
  equation?: boolean;
  style?: CSSProperties;
}) {
  const id = useId().replace(/:/g, "");
  const [x, y, r, b] = box;
  return (
    <svg
      role="img"
      aria-label={alt}
      viewBox={`${x} ${y} ${r - x} ${b - y}`}
      style={style}
    >
      {equation ? (
        <>
          <defs>
            <filter id={id} colorInterpolationFilters="sRGB">
              <feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  -.2126 -.7152 -.0722 0 1" />
            </filter>
            <mask
              id={id + "m"}
              x={x}
              y={y}
              width={r - x}
              height={b - y}
              maskUnits="userSpaceOnUse"
            >
              <image
                href={layout.original}
                width={layout.width}
                height={layout.height}
                preserveAspectRatio="none"
                filter={`url(#${id})`}
              />
            </mask>
          </defs>
          <rect
            x={x}
            y={y}
            width={r - x}
            height={b - y}
            fill="currentColor"
            mask={`url(#${id}m)`}
          />
        </>
      ) : (
        <image
          href={layout.original}
          width={layout.width}
          height={layout.height}
          preserveAspectRatio="none"
        />
      )}
    </svg>
  );
}

export function FormulaWord({ text }: { text: string }) {
  const pdf = useContext(PdfContext);
  if (!pdf) return text;
  return text.split(/(BBLMATH\d+X)/g).map((part, i) => {
    const math = pdf.layout.formulas?.[part];
    if (!math) return part;
    const [x, y, r, b] = math.box;
    return (
      <PdfCrop
        equation
        key={i}
        layout={pdf.layout}
        box={math.box}
        alt={math.alt}
        style={{
          display: "inline-block",
          width: (r - x) / math.em + "em",
          height: (b - y) / math.em + "em",
          verticalAlign: -math.descent + "em",
        }}
      />
    );
  });
}
type CellProps = {
  children: ReactNode;
  className: string;
  hidden: boolean;
  region: Extract<Region, { kind: "text" }>;
  translated: boolean;
  column: number;
  sheet: HTMLDivElement | null;
  paragraph: number;
  note: boolean;
};
export function PdfCellPair({className, cells}: {className: string; cells: CellProps[]}) {
  const [sourceRatio, setSourceRatio] = useState(1);
  return <div data-reading-row className={className}>
    {cells.map(cell => <PdfCell key={cell.translated ? "translation" : "original"} {...cell}
      maxFontRatio={cell.translated ? sourceRatio : 1}
      onFit={cell.translated ? undefined : setSourceRatio}/>)}
  </div>;
}

function PdfCell({
  children,
  className,
  hidden,
  region,
  translated,
  column,
  sheet,
  paragraph,
  note,
  maxFontRatio,
  onFit,
}: CellProps & { maxFontRatio: number; onFit?: (ratio: number) => void }) {
  const pdf = useContext(PdfContext)!;
  const { layout, positioned } = pdf;
  const [cropX, cropY, cropRight, cropBottom] = pdfViewBox(layout, pdf.trimMargins);
  const cropWidth = cropRight - cropX;
  const cropHeight = cropBottom - cropY;
  const ref = useRef<HTMLDivElement>(null);
  const placeholder = useRef<HTMLDivElement>(null);
  // A stable portal keeps the selected word and its pronunciation/definition
  // anchor alive as the paragraph moves between the row and the PDF viewport.
  const [host] = useState(() => {
    const node = document.createElement("div");
    node.className = css.passageHost;
    return node;
  });
  useLayoutEffect(() => {
    const parent = positioned ? sheet : placeholder.current;
    parent?.appendChild(host);
    return () => host.remove();
  }, [positioned, sheet, host]);
  const [x, y, r, b] = region.titleBox || (translated && region.captionBox) || region.box;
  const [left, top, width, height, angle] = region.frame ?? [
    x,
    y,
    r - x,
    b - y,
    0,
  ];
  // Allow translated text to borrow clear space, stopping before the next
  // printed block. Panel labels already have parser-assigned bounds.
  const room = useMemo(() => {
    if (!translated || region.frame || region.titleBox) return { width, height };
    const pad = region.size * 0.35;
    let right = region.panelLabel
      ? r
      : Math.min(cropRight, Math.max(r, layout.width - Math.min(x, layout.width * 0.05)));
    let bottom = Math.min(cropBottom, b + region.size * 3);
    for (const other of layout.regions) {
      if (other === region) continue;
      const box = (other.kind === "text" && other.captionBox) || other.box;
      if (box[1] < b && box[3] > y && box[0] >= r - pad)
        right = Math.min(right, box[0] - pad);
    }
    right = Math.max(r, right);
    for (const other of layout.regions) {
      if (other === region) continue;
      const box = (other.kind === "text" && other.captionBox) || other.box;
      if (box[0] < right && box[2] > x && box[1] >= b - pad)
        bottom = Math.min(bottom, box[1] - pad);
    }
    return { width: right - x, height: Math.max(height, bottom - y) };
  }, [layout, region, translated, x, y, r, b, width, height, cropRight, cropBottom]);
  useLayoutEffect(() => {
    const el = ref.current;
    const cell = el?.parentElement;

    if (!el || !cell || !sheet || !positioned) return;
    const fit = () => {
      const scale = pixelsPerPoint;
      const originalSize = region.size * scale;
      if (!Number.isFinite(originalSize) || originalSize <= 0) return;
      el.dataset.measuring = "";
      // Match the source's displayed type even when its own PDF box forced
      // it below the printed size. Keep the ratio independent of pane width.
      const preferred = originalSize * maxFontRatio;
      cell.style.width = width * scale + "px";
      cell.style.height = height * scale + "px";
      el.style.fontSize = preferred + "px";
      const over = () =>
        el.scrollHeight > cell.clientHeight + 1 ||
        el.scrollWidth > cell.clientWidth + 1;
      if (over() && room.width > width)
        cell.style.width = room.width * scale + "px";
      if (over() && room.height > height)
        cell.style.height = room.height * scale + "px";
      if (over()) {
        let lo = Math.min(1, preferred),
          hi = preferred;
        for (let i = 0; i < 9; i++) {
          const mid = (lo + hi) / 2;
          el.style.fontSize = mid + "px";
          if (over()) hi = mid;
          else lo = mid;
        }
        el.style.fontSize = lo + "px";
      }
      delete el.dataset.measuring;
      onFit?.(Math.min(1, parseFloat(el.style.fontSize) / originalSize));
    };
    fit();
    const observer = new ResizeObserver(fit);
    if (el.firstElementChild) observer.observe(el.firstElementChild);
    document.fonts.addEventListener("loadingdone", fit);
    return () => {
      observer.disconnect();
      document.fonts.removeEventListener("loadingdone", fit);
      cell.style.removeProperty("width");
      cell.style.removeProperty("height");
    };
  }, [region, sheet, positioned, width, height, room, maxFontRatio, onFit]);
  const style: CSSProperties = positioned
    ? {
        left: ((left - cropX) / cropWidth) * 100 + "%",
        top: ((top - cropY) / cropHeight) * 100 + "%",
        width: (width / cropWidth) * 100 + "%",
        height: (height / cropHeight) * 100 + "%",
        transform: angle ? `rotate(${angle}deg)` : undefined,
        color: pdfInk(region.color),
        fontWeight: region.bold ? 700 : 400,
        fontStyle: region.italic ? "italic" : undefined,
        fontFamily: region.serif ? "var(--font-serif)" : "var(--font-sans)",
        textAlign: region.titleBox || (translated && region.panelLabel) ? "center" : undefined,
      }
    : {};
  return (
    <>
      <div
        ref={placeholder}
        className={positioned ? undefined : className}
        inert={hidden}
        hidden={positioned}
      />
      {createPortal(
        <div
          data-pdf-par={paragraph}
          data-note={note || undefined}
          data-pdf-column={positioned ? column : undefined}
          data-rotated={angle || undefined}
          data-pdf-title={(positioned && !!region.titleBox) || undefined}
          className={positioned ? css.position : undefined}
          inert={hidden}
          style={style}
        >
          <div
            ref={ref}
            className={positioned ? css.ink : undefined}
            style={{ fontSize: positioned ? undefined : "inherit" }}
          >
            {children}
          </div>
        </div>,
        host
      )}
    </>
  );
}

export function pdfInk(color?: string) {
  if (!color || !/^#[0-9a-f]{6}$/i.test(color)) return color;
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16));
  if (Math.max(r, g, b) - Math.min(r, g, b) < 35) return "var(--foreground)";
  return `color-mix(in srgb, ${color} 55%, var(--foreground))`;
}
