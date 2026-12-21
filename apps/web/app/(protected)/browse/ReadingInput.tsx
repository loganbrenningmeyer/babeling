"use client";
import { phoneLogin } from "@/components/mobile/PhoneSignIn";

import { displayGutenbergAuthor } from "./feature/types/gutendex";
import { recoveryCopy } from "@/app/i18n/recovery";
import { useEffect, useRef, useState, useTransition } from "react";
import { useAuth, useClerk } from "@clerk/nextjs";
import { rememberUpload } from "../documents/feature/lib/uploadHandoff";
import { useRouter } from "next/navigation";
import { documentUploadTitle, useUploadPreview } from "@/app/hooks/useUploadPreview";
import { detectImportLanguage } from "./importLanguage";
import { rankedLanguages } from "./readingLanguage";
import { ReadingLanguagePicker } from "./ReadingLanguagePicker";
import { ReadingSelectionWidget } from "./ReadingSelectionWidget";

import { createFileDocument, createTextDocument, UploadFailure } from "./feature/api/documents";

// =========================
// ( User Information / UI Language Providers & Helpers )
// =========================
import { useUserPreferences } from "@/components/UserPreferencesProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { importLanguages, readsOriginalByDefault } from "@/lib/langs";
import { getLangLabel, toUiLang } from "@/app/i18n/messages";

import type { InputSelection } from "./feature/components/TabbedInputCard";

export function ReadingInput({ selection, onDismiss }: { selection: InputSelection; onDismiss?: () => void }) {
  const router = useRouter();
  const { userId, getToken } = useAuth();
  const clerk = useClerk();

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
  const copy = recoveryCopy(uiLang);
  const current = useRef<AbortController | null>(null);
  useEffect(() => () => { current.current?.abort(); }, []);

  const [languageOverride, setLanguageOverride] = useState<{ selection: InputSelection; source: string; target?: string }>();
  const [detected, setDetected] = useState<{ selection: InputSelection; language?: string }>();
  useEffect(() => {
    if (selection.type === "book" || !selection.suggestion) return;
    let current = true;
    void selection.suggestion.then(language => {
      if (current) setDetected({ selection, language });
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
  const preview = useUploadPreview(srcFile);
  const pdf = preview.pdf;
  const metadata = pdf ?? preview.epub;
  const choices = importLanguages(srcFile ? srcFile.name.split(".").pop()?.toLowerCase() : book ? "epub" : "txt");
  function supportedLanguage(value?: string | null) {
    const code = value?.trim().toLowerCase().split(/[-_]/)[0];
    return choices.find(language => language === (code === "ara" ? "ar" : code));
  }
  const fileLanguage = supportedLanguage(metadata?.language);
  const [sampleResult, setSampleResult] = useState<{ metadata: NonNullable<typeof metadata>; language?: string }>();
  useEffect(() => {
    if (!metadata?.sample || fileLanguage) return;
    let active = true;
    void detectImportLanguage(metadata.sample).then(language => {
      if (active) setSampleResult({ metadata, language });
    });
    return () => { active = false; };
  }, [metadata, fileLanguage]);
  const suggestion = sampleResult?.metadata === metadata ? sampleResult : undefined;
  // The displayed pair can look identical in either source direction.
  // Wait for the selected file's language before committing the original.
  const preparingLanguage = languageOverride?.selection !== selection && Boolean(
    preview.preparingPdf || preview.preparingEpub ||
    (metadata?.sample && !fileLanguage && !suggestion) ||
    (selection.type !== "book" && selection.suggestion && detected?.selection !== selection)
  );
  const title = book?.title ?? preview.title ?? srcText.trim().split(/\r?\n/, 1)[0];
  const readingLanguage = supportedLanguage(prefTgtLang);
  const referenceLanguage = supportedLanguage(prefSrcLang);
  const browserSource = supportedLanguage(browserLang);
  const bookLanguages = [...new Set(book?.languages.map(supportedLanguage).filter(language => language !== undefined))];
  const detectedSource = detected?.selection === selection ? supportedLanguage(detected.language) : undefined;
  const defaultSource = bookLanguages[0] ?? fileLanguage ?? supportedLanguage(suggestion?.language) ?? detectedSource ?? readingLanguage
    ?? (browserSource !== referenceLanguage ? browserSource : undefined)
    ?? (referenceLanguage === "en" ? "es" : "en");
  const localPair = languageOverride?.selection === selection ? languageOverride : undefined;
  const srcLang = localPair?.source ?? defaultSource;
  const targets = rankedLanguages(choices.filter(language => language !== srcLang));
  const suggestedTarget = srcLang === referenceLanguage ? readingLanguage : referenceLanguage ?? readingLanguage;
  const defaultTarget = suggestedTarget && suggestedTarget !== srcLang
    ? suggestedTarget
    : targets[0];
  const tgtLang = localPair?.target ?? defaultTarget;
  const name = (code: string) => code === "ar" ? `${new Intl.DisplayNames([toUiLang(uiLang)], { type: "language" }).of(code)} · Beta` : getLangLabel(code, m.langs);
  const languages = [...choices].sort((a, b) => name(a).localeCompare(name(b), toUiLang(uiLang)));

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
    signal: AbortSignal;
  }) {
    const res = await fetch("/api/gutendex/download", {
      method: "POST",
      signal: args.signal,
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
    if (activeStage || preparingLanguage || current.current) return;
    if (!userId) {
      if (!phoneLogin(clerk, "/browse")) clerk.openSignIn();
      return;
    }
    // Freeze the visible pair while the document is being created.
    changeLanguages(srcLang, tgtLang);

    const controller = new AbortController();
    current.current = controller;
    const { signal } = controller;
    const timer = setTimeout(() => controller.abort(new DOMException("Timeout", "TimeoutError")), 180000);
    let step: "download" | "auth" | "save" = "download";
    function cancellable<T>(task: Promise<T>) {
      return Promise.race([task, new Promise<never>((_, reject) => {
        if (signal.aborted) reject(signal.reason);
        else signal.addEventListener("abort", () => reject(signal.reason), { once: true });
      })]);
    }
    try {
      let file = srcFile;
      if (book?.epubUrl) {
        setStage("downloadingBook");
        file = await fetchSelectedGutenbergFile({ title: book.title, epubUrl: book.epubUrl, format: "application/epub+zip", signal });
      }

      let result;
      if (file) {
        setStage("preparingUpload");
        step = "auth";
        const token = await cancellable(getToken({ template: "backend" }));
        if (!token) throw new Error("Missing backend token");

        const title = book?.title || await cancellable(documentUploadTitle(file, m.reader.toc.untitledDocument));
        if (signal.aborted) throw signal.reason;
        step = "save";
        setStage("uploadingDocument");
        result = await createFileDocument({
          title, signal,
          srcLang,
          file,
          token,
          onUploaded: () => {
            if (current.current === controller && !signal.aborted) setStage("preparingPages");
          },
        });
      } else {
        step = "save";
        setStage("savingText");
        result = await createTextDocument({ title: m.reader.toc.untitledDocument, srcLang, text: srcText, signal });
      }

      if (signal.aborted) throw signal.reason;
      if (userId && result.reader) rememberUpload(userId, result.reader);
      startNavigation(() => {
        router.push(`/documents/${result.documentId}?tgt=${encodeURIComponent(tgtLang)}&page=1`);
      });
    } catch (cause) {
      // XHR reports both cancellation and network failure with status zero.
      // The controller distinguishes an intentional stop from a timeout.
      if (signal.aborted && signal.reason?.name === "AbortError") {
        setCreateError(null);
        return;
      }
      const status = cause instanceof UploadFailure ? cause.status : 0;
      if (step === "save" && (!status || status >= 500 || signal.aborted)) setCreateError(copy.uncertain);
      else if (signal.aborted) setCreateError(m.browse.requestFailed);
      else if (step === "download") setCreateError(copy.download);
      else if (step === "auth" || status === 401) setCreateError(m.browse.signInRequired);
      else if (cause instanceof UploadFailure && status === 413) {
        setCreateError(cause.sizeDetail ? `${copy.large} ${cause.sizeDetail}` : copy.large);
      } else if ([400, 415, 422].includes(status)) setCreateError(copy.invalid);
      else if (status === 429) setCreateError(copy.busy);
      else setCreateError(m.browse.createFailed);
    } finally {
      clearTimeout(timer);
      current.current = null;
      setStage(null);
    }
  }

  return (
    <>
      <ReadingSelectionWidget
        kind={selection.type}
        onDismiss={onDismiss}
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
        coverUrl={book?.coverUrl ?? preview.coverUrl}
        pdfCover={Boolean(pdf)}
        busy={!!activeStage || preparingLanguage}
        error={createError}
        busyLabel={statusLabel}
        stopAction={stage ? { label: copy.cancel, onClick: () => current.current?.abort() } : undefined}
        onStart={onClickTranslate}
      />

    </>
  );
}
