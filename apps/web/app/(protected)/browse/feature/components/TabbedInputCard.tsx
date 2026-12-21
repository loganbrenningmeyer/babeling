"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { cn } from "@/lib/utils";

import { ChevronDown, Clipboard, FileUp, BookSearch } from "lucide-react";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { GutendexBook } from "../types/gutendex";
import { DialogClose } from "@/components/ui/dialog";
import { useMessages } from "@/app/hooks/useMessages";
import { Textarea } from "@/components/ui/textarea";

import { UploadSurface } from "@/app/components/UploadSurface";
import styles from "../../ReadingInput.module.css";
import { ImportEbookPanel, type BookSearchState } from "./ImportEbook/ImportEbookPanel";

import type { LangLabels, UploadMessages } from "@/app/i18n/messages";

import { detectImportLanguage, type LanguageSuggestion } from "../../importLanguage";

type TabKey = "paste" | "upload" | "import";

export type InputSelection =
  | { type: "text"; text: string; suggestion?: LanguageSuggestion }
  | { type: "file"; file: File; suggestion?: LanguageSuggestion }
  | { type: "book"; book: GutendexBook; search: BookSearchState };

export function TabbedInputCard({
  initial, onConfirm, langLabels, uploadMsgs,
}: {
  initial?: InputSelection;
  onConfirm?: (selection: InputSelection) => void;
  langLabels: LangLabels;
  uploadMsgs: UploadMessages;
}) {
  const [tab, setTab] = useState<TabKey>(initial?.type === "text" ? "paste" : initial?.type === "file" ? "upload" : "import");
  const editorId = useId();
  const [editorExpanded, setEditorExpanded] = useState(false);
  const resizeLabel = editorExpanded ? uploadMsgs.pasteText.collapse : uploadMsgs.pasteText.expand;
  const [text, setText] = useState(initial?.type === "text" ? initial.text : "");
  const [file, setFile] = useState<File | null>(initial?.type === "file" ? initial.file : null);
  const [bookSelection, setBookSelection] = useState(initial?.type === "book" ? initial : null);
  const { library } = useMessages();
  let draft: InputSelection | null = null;
  if (tab === "paste" && text.trim()) draft = { type: "text", text };
  if (tab === "upload" && file) draft = { type: "file", file };
  if (tab === "import" && bookSelection?.book.epubUrl) draft = bookSelection;

  const input = tab === "paste" ? text : tab === "upload" && file?.name.toLowerCase().endsWith(".txt") ? file : null;
  const lastDetection = useRef<{ input: File | string; suggestion: LanguageSuggestion } | null>(null);
  const suggest = useCallback((value: File | string) => {
    if (lastDetection.current?.input !== value) {
      lastDetection.current = { input: value, suggestion: detectImportLanguage(value) };
    }
    return lastDetection.current.suggestion;
  }, []);

  useEffect(() => {
    if (!input) return;
    const timer = window.setTimeout(() => suggest(input), typeof input === "string" ? 200 : 0);
    return () => window.clearTimeout(timer);
  }, [input, suggest]);

  function confirm() {
    if (!draft) return;
    onConfirm?.(input && draft.type !== "book" ? { ...draft, suggestion: suggest(input) } : draft);
  }

  const tabClassName = cn(
    "h-full inline-flex min-w-0 items-center justify-center overflow-hidden",
    "gap-1 px-1 py-2 text-xs sm:gap-2 sm:px-3 sm:text-sm",
    "!rounded-none shadow-none",
    "!border-x-0 !border-t-0 !border-b-2 border-transparent",
    "data-[state=inactive]:text-muted-foreground/60",
    "data-[state=active]:!bg-transparent dark:data-[state=active]:!bg-transparent",
    "data-[state=active]:!border-x-0 data-[state=active]:!border-t-0 data-[state=active]:!border-b-2",
    "data-[state=active]:!border-b-current",
    "data-[state=active]:shadow-none",
  );

  return (
    <div className={styles.input}>
      <Tabs
        value={tab}
        onValueChange={(v) => setTab(v as TabKey)}
        className={cn(styles.tabs, "min-w-0 gap-0 overflow-hidden border border-border")}
      >

        {/* -------------------------
        * Top Bar (input type tabs)
        * ------------------------- */}
        <div className="font-sans h-12 shrink-0 bg-card px-1 sm:px-2 border-b">
          <TabsList className="grid h-full w-full grid-cols-3 items-stretch gap-1 bg-transparent p-0 sm:gap-4">
            {/* -------------------------
            * Gutenberg Ebook Import
            * ------------------------- */}
            <TabsTrigger value="import" className={tabClassName}>
              <BookSearch className="h-4 w-4" />
              <span className="min-w-0 truncate">{uploadMsgs.tabs.importEbook}</span>
            </TabsTrigger>
            {/* -------------------------
            * File Upload
            * ------------------------- */}
            <TabsTrigger value="upload" className={tabClassName}>
              <FileUp className="h-4 w-4" />
              <span className="min-w-0 truncate">{uploadMsgs.tabs.uploadFile}</span>
            </TabsTrigger>
            {/* -------------------------
            * Paste
            * ------------------------- */}
            <TabsTrigger value="paste" className={tabClassName}>
              <Clipboard className="h-4 w-4" />
              <span className="min-w-0 truncate">{uploadMsgs.tabs.pasteText}</span>
            </TabsTrigger>
          </TabsList>
        </div>

        {/* -------------------------
        * Content area
        * ------------------------- */}
        <div className="min-h-0 flex-1 overflow-hidden">
          {/* -------------------------
          * ( Import Ebook )
          * ------------------------- */}
          <TabsContent forceMount value="import" className="m-0 flex h-full min-w-0 overflow-hidden data-[state=inactive]:hidden">
            <ImportEbookPanel
              initialSearch={initial?.type === "book" ? initial.search : undefined}
              selectedBookId={bookSelection?.book.id ?? null}
              onClearSelection={() => setBookSelection(null)}
              onSelectBook={(book, search) => setBookSelection({ type: "book", book, search })}
              langLabels={langLabels}
              msgs={uploadMsgs.importEbook}
            />
          </TabsContent>
          {/* -------------------------
          * ( File Upload ): Drop or browse
          * ------------------------- */}
          <TabsContent value="upload" data-input-panel="upload" className="m-0 h-full overflow-y-auto p-2 sm:p-3">
            <UploadSurface file={file} onFileChange={setFile} labels={uploadMsgs.uploadFile} previewPdf={Boolean(onConfirm)} />
          </TabsContent>
          {/* -------------------------
          * ( Paste ): Text input
          * ------------------------- */}
          <TabsContent value="paste" data-input-panel="paste" data-expanded={editorExpanded} className="m-0 flex h-full flex-col bg-card">
            <Textarea dir="auto"
              id={editorId}
              rows={7}
              aria-label={uploadMsgs.tabs.pasteText}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={uploadMsgs.pasteText.pasteOrType}
              className="
                font-sans
                field-sizing-fixed min-h-0 flex-1 overflow-y-auto overscroll-contain
                resize-none p-4 text-base leading-6 md:text-base
                rounded-none
                border-0 bg-card
                shadow-none focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue focus-visible:ring-0
                placeholder:text-muted-foreground/60
              "
            />
            <button
              type="button"
              aria-controls={editorId}
              aria-expanded={editorExpanded}
              aria-label={resizeLabel}
              title={resizeLabel}
              onClick={() => setEditorExpanded(expanded => !expanded)}
              className="grid h-7 w-12 shrink-0 cursor-pointer place-items-center self-center text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-current"
            >
              <ChevronDown aria-hidden="true" className={cn("size-4", editorExpanded && "rotate-180")} />
            </button>
          </TabsContent>
        </div>
      </Tabs>
      {onConfirm && (
        <footer className={styles.actions}>
          <DialogClose asChild>
            <button type="button" className={styles.cancelAction}>{library.cancel}</button>
          </DialogClose>
          <button type="button" disabled={!draft} className={styles.selectAction}
            onClick={confirm}>
            {uploadMsgs.select}
          </button>
        </footer>
      )}
    </div>
  );
}
