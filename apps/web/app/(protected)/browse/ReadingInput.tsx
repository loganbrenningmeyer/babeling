"use client";

import { displayGutenbergAuthor } from "./feature/types/gutendex";
import { useEffect, useState, useTransition } from "react";
import { useAuth, useClerk } from "@clerk/nextjs";
import { rememberUpload } from "../documents/feature/lib/uploadHandoff";
import { useRouter } from "next/navigation";
import { documentUploadTitle, useUploadPreview } from "@/app/hooks/useUploadPreview";
import { detectImportLanguage } from "./importLanguage";
import { rankedLanguages } from "./readingLanguage";
import { ReadingLanguagePicker } from "./ReadingLanguagePicker";
import { ReadingSelectionWidget } from "./ReadingSelectionWidget";

import { createFileDocument, createTextDocument } from "./feature/api/documents";

// =========================
// ( User Information / UI Language Providers & Helpers )
// =========================
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { readsOriginalByDefault } from "@/lib/langs";
import { getLangLabel, toUiLang } from "@/app/i18n/messages";

import type { InputSelection } from "./feature/components/TabbedInputCard";
import { TRANSLATION_LANGS } from "@/types/langs";

function supportedLanguage(value: string | null) {
  const code = value?.toLowerCase().split("-")[0];
  return TRANSLATION_LANGS.find(language => language === code);
}

export function ReadingInput({ selection }: { selection: InputSelection }) {
  const router = useRouter();
  const { userId, getToken } = useAuth();
  const { openSignIn } = useClerk();

  const {
    browserLang,
    uiLang,
    srcLang: prefSrcLang,
    tgtLang: prefTgtLang,
  } = useUserPreferences();

  // -------------------------
  // Use UI language messages from user preferences
  // -------------------------
  const m = useMessages();

  const [languageOverride, setLanguageOverride] = useState<{ selection: InputSelection; source: string; target?: string }>();
  const [detected, setDetected] = useState<{ selection: InputSelection; language: string }>();
  useEffect(() => {
    if (selection.type === "book" || !selection.suggestion) return;
    let current = true;
    void selection.suggestion.then(language => {
      if (current && language) setDetected({ selection, language });
    });
    return () => { current = false; };
  }, [selection]);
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
  const preview = useUploadPreview(srcFile, true);
  const pdfFile = srcFile && /\.pdf$/i.test(srcFile.name) ? srcFile : null;
  const [pdfPreview, setPdfPreview] = useState<{ file: File; language?: string; cover?: string }>();
  useEffect(() => {
    if (!pdfFile || !userId) return;
    const controller = new AbortController();
    async function read(file: File) {
      const token = await getToken({ template: "backend" });
      if (controller.signal.aborted) return;
      if (!token) throw Error("PDF preview unavailable");
      const body = new FormData();
      body.set("file", file);
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/documents/pdf-preview`, {
        method: "POST", body, signal: controller.signal, headers: {Authorization: `Bearer ${token}`},
      });
      if (!response.ok) throw Error("PDF preview unavailable");
      const data = await response.json() as { language: string | null; sample: string; cover: string | null };
      const language = supportedLanguage(data.language) ?? await detectImportLanguage(data.sample);
      if (!controller.signal.aborted) setPdfPreview({ file, language, cover: data.cover ?? undefined });
    }
    void read(pdfFile).catch(() => {
      if (!controller.signal.aborted) setPdfPreview({ file: pdfFile });
    });
    return () => controller.abort();
  }, [pdfFile, userId, getToken]);
  const currentPdf = pdfPreview?.file === pdfFile ? pdfPreview : undefined;
  const preparingPdf = !!(pdfFile && userId && !currentPdf && languageOverride?.selection !== selection);
  const title = book?.title ?? preview.title ?? srcText.trim().split(/\r?\n/, 1)[0];
  const readingLanguage = supportedLanguage(prefTgtLang);
  const referenceLanguage = supportedLanguage(prefSrcLang);
  const browserSource = supportedLanguage(browserLang);
  const bookLanguages = [...new Set(book?.languages.map(supportedLanguage).filter(language => language !== undefined))];
  const detectedSource = detected?.selection === selection ? detected.language : undefined;
  const defaultSource = bookLanguages[0] ?? currentPdf?.language ?? detectedSource ?? readingLanguage
    ?? (browserSource !== referenceLanguage ? browserSource : undefined)
    ?? (referenceLanguage === "en" ? "es" : "en");
  const localPair = languageOverride?.selection === selection ? languageOverride : undefined;
  const srcLang = localPair?.source ?? defaultSource;
  const targets = rankedLanguages(TRANSLATION_LANGS.filter(language => language !== srcLang));
  const suggestedTarget = srcLang === referenceLanguage ? readingLanguage : referenceLanguage ?? readingLanguage;
  const defaultTarget = suggestedTarget && suggestedTarget !== srcLang
    ? suggestedTarget
    : targets[0];
  const tgtLang = localPair?.target ?? defaultTarget;
  const name = (code: string) => getLangLabel(code, m.langs);
  const languages = [...TRANSLATION_LANGS].sort((a, b) => name(a).localeCompare(name(b), toUiLang(uiLang)));

  function changeLanguages(source: string, target?: string) {
    setLanguageOverride({ selection, source, target });
    setCreateError(null);
  }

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
        .trim() || m.upload.importEbook.importedBook;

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
    if (activeStage || preparingPdf) return;
    if (!userId) {
      openSignIn();
      return;
    }
    // Freeze the visible pair while the document is being created.
    changeLanguages(srcLang, tgtLang);

    try {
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
          title: book?.title || await documentUploadTitle(file, m.reader.toc.untitledDocument),
          srcLang,
          file,
          token,
          onUploaded: () => setStage("preparingPages"),
        });
      } else {
        setStage("savingText");
        result = await createTextDocument({ title: m.reader.toc.untitledDocument, srcLang, text: srcText });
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
        languagePicker={
          <ReadingLanguagePicker disabled={!!activeStage} name={name}
            readingIsSource={readsOriginalByDefault(srcLang, tgtLang, toUiLang(uiLang))}
            source={{
              label: m.upload.textLanguage,
              languages: bookLanguages.length ? bookLanguages : languages,
              value: srcLang,
              onChange: bookLanguages.length === 1
                ? undefined
                : source => changeLanguages(source),
            }}
            target={{
              label: m.upload.translateTo,
              languages: targets,
              value: tgtLang,
              onChange: target => changeLanguages(srcLang, target),
            }} />
        }
        coverUrl={book?.coverUrl ?? currentPdf?.cover ?? preview.coverUrl}
        coverStyle={pdfFile ? {objectFit:"contain", aspectRatio:"auto"} : undefined}
        busy={!!activeStage || preparingPdf}
        error={createError}
        onStart={onClickTranslate}
      />
      <span role="status" className="sr-only">{statusLabel}</span>
    </>
  );
}
