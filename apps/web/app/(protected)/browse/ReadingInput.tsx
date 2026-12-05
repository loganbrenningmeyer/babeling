"use client";

import { displayGutenbergAuthor } from "./feature/types/gutendex";
import { useState, useTransition } from "react";
import { useAuth, useClerk } from "@clerk/nextjs";
import { rememberUpload } from "../documents/feature/lib/uploadHandoff";
import { useRouter } from "next/navigation";
import { ReadingSelectionWidget } from "./ReadingSelectionWidget";

import { createFileDocument, createTextDocument } from "./feature/api/documents";

// =========================
// ( User Information / UI Language Providers & Helpers )
// =========================
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";

import type { InputSelection } from "./feature/components/TabbedInputCard";
import { TRANSLATION_LANGS } from "@/types/langs";

export function ReadingInput({ selection }: { selection: InputSelection }) {
  const router = useRouter();
  const { userId, getToken } = useAuth();
  const { openSignIn } = useClerk();

  const {
    browserLang,
    srcLang: prefSrcLang,
    tgtLang: prefTgtLang,
  } = useUserPreferences();

  // -------------------------
  // Use UI language messages from user preferences
  // -------------------------
  const m = useMessages();

  const [stage, setStage] = useState<keyof typeof m.upload.progress | null>(null);
  const [openingReader, startNavigation] = useTransition();
  const [createError, setCreateError] = useState<string | null>(null);
  const activeStage = openingReader ? "openingReader" : stage;
  const statusLabel = activeStage ? m.upload.progress[activeStage] : "";

  // -------------------------
  // Set source / target language codes & labels
  // -------------------------
  const srcFile = selection.type === "file" ? selection.file : null;
  const srcText = selection.type === "text" ? selection.text : "";
  const book = selection.type === "book" ? selection.book : null;
  const title = book?.title ?? srcFile?.name ?? srcText.trim().split(/\r?\n/, 1)[0];
  const defaultSource = browserLang === prefTgtLang ? (browserLang === "en" ? "es" : "en") : browserLang;
  const importedLanguage = TRANSLATION_LANGS.find(lang => book?.languages.includes(lang));
  const srcLang = importedLanguage ?? prefSrcLang ?? defaultSource;
  const target = prefTgtLang ?? (srcLang === "es" ? "en" : "es");
  const tgtLang = importedLanguage === target ? TRANSLATION_LANGS.find(lang => lang !== target)! : target;

  /**************************
   * `fetchSelectedGutenbergFile()`
   * -- Downloads the selected Gutendex EPUB through a local proxy route
   *    so the browser never hits the external EPUB URL directly
   **************************/
  async function fetchSelectedGutenbergFile(args: {
    title: string;
    format: string;
    epubUrl: string;
  }) {
    const res = await fetch("/api/gutendex/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        epub_url: args.epubUrl,
      }),
      cache: "no-store",
    });

    if (!res.ok) {
      let message = "Failed to download selected eBook";

      try {
        const data = (await res.json()) as { error?: string };
        if (data?.error) {
          message = data.error;
        }
      } catch {
        // Ignore JSON parse errors and keep the default message
      }

      throw new Error(message);
    }

    const blob = await res.blob();
    const normalizedTitle =
      args.title
        .replace(/[<>:"/\\|?*\u0000-\u001F]+/g, " ")
        .replace(/\s+/g, " ")
        .trim() || "Imported eBook";

    return new File(
      [blob],
      `${normalizedTitle}.epub`,
      { type: blob.type || args.format },
    );
  }

  /**************************
   * `onClickTranslate()`
   * -- Uploads or loads document to/from database, then begins reading session
   **************************/
  async function onClickTranslate() {
    if (activeStage) return;
    if (!userId) {
      openSignIn();
      return;
    }
    setCreateError(null);

    try {
      const normalizedFileTitle = srcFile?.name
        .replace(/\.[^/.]+$/, "")
        .replace(/[-_]+/g, " ")
        .trim();
      const documentTitle =
        book?.title ||
        normalizedFileTitle ||
        "Untitled document";

      let file = srcFile;
      if (book?.epubUrl) {
        setStage("downloadingBook");
        file = await fetchSelectedGutenbergFile({ title: book.title, epubUrl: book.epubUrl, format: "application/epub+zip" });
      }

      let result;
      if (file) {
        setStage("preparingUpload");
        const token = await getToken({ template: "backend" });
        if (!token) throw new Error("Missing backend token");

        setStage("uploadingDocument");
        result = await createFileDocument({
          title: documentTitle,
          srcLang,
          file,
          token,
          onUploaded: () => setStage("preparingPages"),
        });
      } else {
        setStage("savingText");
        result = await createTextDocument({ title: documentTitle, srcLang, text: srcText });
      }

      if (userId && result.reader) rememberUpload(userId, result.reader);
      startNavigation(() => {
        router.push(`/documents/${result.documentId}?tgt=${encodeURIComponent(tgtLang)}&page=1`);
      });
    } catch {
      setCreateError(m.browse.createFailed);
    } finally {
      setStage(null);
    }
  }

  return (
    <>
      <ReadingSelectionWidget
        kind={selection.type}
        title={title}
        author={book?.authors.map(displayGutenbergAuthor).join(" · ")}
        sourceLanguage={srcLang}
        targetLanguage={tgtLang}
        coverUrl={book?.coverUrl}
        busy={!!activeStage}
        error={createError}
        onStart={onClickTranslate}
      />
      <span role="status" className="sr-only">{statusLabel}</span>
    </>
  );
}
