"use client";

import { timedFetch } from "@/lib/timedFetch";
import { useEffect, useId, useMemo, useState } from "react";
import { FileText, TextWrap } from "lucide-react";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import type { SavedPage, SavedPageBlock } from "../../types/document";
import type { Layout } from "./PdfLayout";
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { toUiLang } from "@/app/i18n/messages";
import styles from "@/components/ScopeControl/ScopeControl.module.css";
import css from "./ReaderLayout.module.css";
import { ReadingFilterToggle } from "@/app/components/ReadingFilterToggle";
import { ReadingSlider } from "./ReadingSlider";

export function useSavedPdf(
  documentId: number | undefined,
  page: SavedPage | null
) {
  const url =
    documentId && page?.pdfLayoutId
      ? `/api/documents/${documentId}/images/${page.pdfLayoutId}?view=academic-layout`
      : null;
  const [loaded, setLoaded] = useState<{
    url: string;
    layout: Layout | null;
  }>();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!url || !page) return;
    const controller = new AbortController();
    timedFetch(url, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw Error("Page artwork unavailable");
        const layout: Layout = await response.json();
        if (layout.version !== 1 || !Array.isArray(layout.regions))
          throw Error("Unsupported page layout");
        const textRegions = layout.regions.filter(r => r.kind === "text");
        if (textRegions.length !== page.blocks.length || textRegions.some((r,i) => r.text !== page.blocks[i].text))
          throw Error("Page layout does not match its saved passages");
        if (!controller.signal.aborted) setLoaded({ url, layout });
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoaded({ url, layout: null });
      });
    return () => controller.abort();
  }, [url, attempt, page]);
  const layout = loaded?.url === url ? loaded?.layout : undefined;
  const renderedPage = useMemo(() => {
    if (!page || !layout) return page;
    // The response was validated against saved text order above. Artwork
    // indices may change when a tiled scan is combined into one image.
    let passage = 0;
    const blocks: SavedPageBlock[] = layout.regions.map((r, i) => {
      if (r.kind === "text")
        return { ...page.blocks[passage++], blockIndex: i, display: { runs: r.runs }, text: r.text };
      // The PDF grid indexes crops within this page's artwork by region number.
      return {
        id: -(i + 1),
        blockIndex: i,
        blockType: "image",
        documentImageId: i + 1,
        tag: null,
        text: null,
        alt: r.kind === "formula" ? "Original equation" : r.kind === "table" ? "Original table" : "PDF illustration",
      };
    });
    return { ...page, blocks };
  }, [page, layout]);
  return {
    layout,
    page: renderedPage,
    pending: !!url && layout === undefined,
    error: !!url && layout === null,
    retry: () => {
      setLoaded(undefined);
      setAttempt((v) => v + 1);
    },
  };
}

export function PdfSettings({
  fixed,
  zoom,
  onFixed,
  onZoom,
  trimMargins,
  onTrimMargins,
  inert,
  pageStyle,
  available,
}: {
  fixed: boolean;
  zoom: number;
  onFixed: (value: boolean) => void;
  onZoom: (value: number) => void;
  trimMargins: boolean;
  onTrimMargins: (value: boolean) => void;
  inert: boolean;
  pageStyle?: string;
  available: boolean;
}) {
  const { uiLang } = useUserPreferences();
  const group = useId();
  const originalSelected = fixed && available;
  const [title, mode, original, reflow, scale, margins] = {
    pt: [
      "Configurações do PDF",
      "Layout do PDF",
      "PDF original",
      "Texto adaptável",
      "Zoom do PDF",
      "Cortar margens em branco",
    ],
    en: [
      "PDF settings",
      "PDF layout",
      "Original PDF",
      "Reflow text",
      "PDF zoom",
      "Trim blank margins",
    ],
    fr: [
      "Réglages du PDF",
      "Mise en page du PDF",
      "PDF original",
      "Texte adaptable",
      "Zoom du PDF",
      "Rogner les marges blanches",
    ],
    es: [
      "Ajustes del PDF",
      "Diseño del PDF",
      "PDF original",
      "Texto adaptable",
      "Zoom del PDF",
      "Recortar márgenes en blanco",
    ],
    de: [
      "PDF-Einstellungen",
      "PDF-Layout",
      "Original-PDF",
      "Fließtext",
      "PDF-Zoom",
      "Leere Ränder abschneiden",
    ],
    ar: [
      "إعدادات PDF",
      "تخطيط PDF",
      "ملف PDF الأصلي",
      "إعادة تنسيق النص",
      "تكبير PDF وتصغيره",
      "قص الهوامش الفارغة",
    ],
    it: [
      "Impostazioni PDF",
      "Layout PDF",
      "PDF originale",
      "Testo adattabile",
      "Zoom PDF",
      "Ritaglia i margini bianchi",
    ],
  }[toUiLang(uiLang)];
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          title={title}
          aria-label={title}
          inert={inert}
          className={`${css.underlineControl} relative grid size-8 shrink-0 cursor-pointer place-items-center text-index-blue`}
        >
          <FileText className="size-4" aria-hidden />
        </button>
      </PopoverTrigger>
      <PopoverContent
        data-page-style={pageStyle}
        align="end"
        sideOffset={4}
        collisionPadding={8}
        aria-label={title}
        className="dropdown-surface w-[17.5rem] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto max-w-[calc(100vw-1rem)] p-1.5 font-sans text-sm"
      >
        <fieldset className={styles.choices}>
          <legend className="font-mono">
            <span className={styles.headingTint}>{mode}</span>
          </legend>
          <div className="grid grid-cols-2 gap-1">
            {[
              { label: original, Icon: FileText, isFixed: true },
              { label: reflow, Icon: TextWrap, isFixed: false },
            ].map(({ label, Icon, isFixed }) => {
              const selected = originalSelected === isFixed;
              return (
                <label key={String(isFixed)} className="min-w-0 flex-col gap-1 text-center has-[:disabled]:pointer-events-none has-[:disabled]:opacity-50">
                  <input type="radio" name={group} checked={selected} disabled={isFixed && !available}
                    onChange={() => onFixed(isFixed)} />
                  <span aria-hidden="true" className="grid h-9 w-full place-items-center rounded-sm border border-border bg-background text-foreground">
                    <Icon size={20} />
                  </span>
                  <span className={`text-xs ${selected ? "font-semibold underline decoration-current decoration-2 underline-offset-4" : ""}`}>
                    {label}
                  </span>
                </label>
              );
            })}
          </div>
          <div className="border-t border-border px-1.5">
            <ReadingFilterToggle label={margins} pressed={trimMargins} disabled={!originalSelected}
              onClick={() => onTrimMargins(!trimMargins)} />
          </div>
        </fieldset>
        <ReadingSlider
          label={scale}
          valueLabel={`${zoom}%`}
          value={zoom}
          min={100}
          max={200}
          step={25}
          defaultValue={100}
          disabled={!originalSelected}
          onChange={onZoom}
        />
      </PopoverContent>
    </Popover>
  );
}
