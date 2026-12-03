"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

import { Clipboard, FileUp, BookSearch } from "lucide-react";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";

import { UploadSurface } from "@/app/components/UploadSurface";
import { ImportEbookPanel } from "./ImportEbook/ImportEbookPanel";

import type { LangLabels } from "@/app/i18n/messages";

type UploadMsgs = {
  tabs: {
    importEbook: string;
    uploadFile: string;
    pasteText: string;
  };
  importEbook: {
    searchBy: string;
    language: string;
    author: string;
    filterByAuthor: string;
    searchGutenberg: string;
    searching: string;
    enterTitle: string;
    booksFound: string;
    showing: string;
    prev: string;
    next: string;
  };
  uploadFile: {
    dragAndDrop: string;
    or: string;
    browseFiles: string;
  };
  pasteText: {
    pasteOrType: string;
  };
};

type TabKey = "paste" | "upload" | "import";

type InputPaylod = 
  | { type: "text"; text: string }
  | { type: "file"; file: File | null }
  | {
      type: "gutenberg";
      bookId: number | null;
      format: string;
      title: string;
      epubUrl: string | null;
      languages: string[];
    };

export function TabbedInputCard({
  className,
  onPayloadChange,
  langLabels,
  uploadMsgs,
}: {
  className?: string;
  onPayloadChange?: (payload: InputPaylod) => void;
  langLabels: LangLabels;
  uploadMsgs: UploadMsgs;
}) {
  // Each tab keeps its draft so switching input modes preserves the current selection.
  const [tab, setTab] = useState<TabKey>("import");

  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);

  // -------------------------
  // Selected Gutendex book metadata
  // -------------------------
  const [bookId, setBookId] = useState<number | null>(null);
  const [format, setFormat] = useState<string>("application/epub+zip");
  const [bookTitle, setBookTitle] = useState("");
  const [epubUrl, setEpubUrl] = useState<string | null>(null);
  const [bookLanguages, setBookLanguages] = useState<string[]>([]);

  // Keep the latest callback available without treating a new callback
  // identity as a change to the active input payload. In particular, the
  // upload page recreates this callback when its language state changes. If
  // that alone re-emits a selected Gutenberg book, the book's original
  // language is applied again immediately after the user swaps languages.
  const onPayloadChangeRef = useRef(onPayloadChange);

  useEffect(() => {
    onPayloadChangeRef.current = onPayloadChange;
  }, [onPayloadChange]);

  // -------------------------
  // Keep parent in sync with active tab
  // -------------------------
  useEffect(() => {
    const notifyPayloadChange = onPayloadChangeRef.current;
    if (!notifyPayloadChange) return;

    if (tab === "paste") notifyPayloadChange({ type: "text", text });
    if (tab === "upload") notifyPayloadChange({ type: "file", file });
    if (tab === "import") {
      notifyPayloadChange({
        type: "gutenberg",
        bookId,
        format,
        title: bookTitle,
        epubUrl,
        languages: bookLanguages,
      });
    }
  }, [tab, text, file, bookId, format, bookTitle, epubUrl, bookLanguages]);

  const tabClassName = cn(
    "h-full inline-flex min-w-0 items-center justify-center overflow-hidden",
    "gap-1 px-1 py-2 text-xs sm:gap-2 sm:px-3 sm:text-sm",
    "!rounded-none shadow-none",
    "!border-x-0 !border-t-0 !border-b-2 border-transparent",
    "data-[state=inactive]:text-muted-foreground/60",
    "data-[state=active]:!bg-transparent dark:data-[state=active]:!bg-transparent",
    "data-[state=active]:!border-x-0 data-[state=active]:!border-t-0 data-[state=active]:!border-b-2",
    "data-[state=active]:border-b-foreground dark:data-[state=active]:border-b-foreground/70",
    "data-[state=active]:shadow-none",
  );

  // Define tab heights depending on tab type
  const tabHeightClass = 
    tab === "import" ? "h-[460px] sm:h-[520px]" : "h-[300px] sm:h-[320px]";

  return (
    <div className={className}>
      <Tabs value={tab} onValueChange={(v) => setTab(v as TabKey)} className="gap-0">
        <div className="overflow-hidden rounded-lg border border-foreground/20 shadow-sm sm:rounded-xl">

          {/* -------------------------
          * Top Bar (input type tabs)
          * ------------------------- */}
          <div className="font-ui h-12 bg-card px-1 sm:px-2 border-b">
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
          <div
            className={cn(
              "overflow-hidden transition-[height] duration-300 ease-in-out",
              tabHeightClass,
            )}
          >
            {/* -------------------------
            * ( Import Ebook )
            * ------------------------- */}
            <TabsContent value="import" className="m-0 h-full min-w-0 overflow-hidden flex">
              <ImportEbookPanel
                selectedBookId={bookId}
                onSelectBook={({ bookId, format, title, epubUrl, languages }) => {
                  setBookId(bookId);
                  setFormat(format);
                  setBookTitle(title);
                  setEpubUrl(epubUrl);
                  setBookLanguages(languages);
                }}
                langLabels={langLabels}
                msgs={uploadMsgs.importEbook}
              />
            </TabsContent>
            {/* -------------------------
            * ( File Upload ): Drop or browse
            * ------------------------- */}
            <TabsContent value="upload" className="m-0 h-full flex">
              <UploadSurface 
                file={file}
                onFileChange={async (file) => {
                  setFile(file);
                  if (!file) return;
                }}
                text={uploadMsgs.uploadFile.dragAndDrop}
                orLabel={uploadMsgs.uploadFile.or}
                browseFilesLabel={uploadMsgs.uploadFile.browseFiles}
                allowedFiles={["txt", "epub", "pdf"]}
                className="h-full flex-1 rounded-none bg-muted/20 p-4 font-ui sm:p-6"
              />
            </TabsContent>
            {/* -------------------------
            * ( Paste ): Text input
            * ------------------------- */}
            <TabsContent value="paste" className="m-0 h-full flex">
              <Textarea 
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={uploadMsgs.pasteText.pasteOrType}
                className="
                  flex-1
                  resize-none p-4 sm:p-5
                  rounded-none
                  border-0 bg-card
                  shadow-none focus-visible:ring-0
                  font-ui placeholder:text-muted-foreground/60
                "
              />
            </TabsContent>
          </div>
        </div>
      </Tabs>

    </div>
  );
}
