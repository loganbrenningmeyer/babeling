"use client";

import Image from "next/image";
import { SignInButton, useAuth, useClerk } from "@clerk/nextjs";
import { useEffect, useMemo, useState, useRef } from "react";
import { PdfSettings } from "@/app/(protected)/documents/feature/components/Reader/SavedPdf";
import { ReaderShell } from "@/app/(protected)/documents/feature/components/ReaderShell";
import type { ReaderPane } from "@/app/(protected)/documents/feature/components/Reader/ParagraphGrid";
import { useReaderInteraction } from "@/app/(protected)/documents/feature/hooks/useReaderInteraction";
import {
  makeReaderSession,
  makeEmptyReaderSession,
} from "@/app/(protected)/documents/feature/lib/session";
import type { SavedPage } from "@/app/(protected)/documents/feature/types/document";
import type { BlurMode } from "@/app/(protected)/documents/feature/types/blur";
import {
  useReaderPageStyle,
  type ReaderPageStylePreference,
} from "@/app/(protected)/documents/feature/hooks/useReaderPageStyle";
import { useMessages } from "@/app/hooks/useMessages";
import { enabledLanguages } from "@/types/languageOrder";
import { PdfContext } from "@/app/(protected)/documents/feature/components/Reader/PdfLayout";
import {
  json,
  prepare,
  sample,
  type PdfDocument,
  type PreparedPage,
} from "./pages";
import css from "./reader.module.css";

const PDF_LANGS = enabledLanguages("pdf");
const resumeKey = "babeling.pdf-reader.resume.v1";
const initial = {
  doc: sample,
  n: 1,
  src: "en",
  tgt: "fr",
  fixed: true,
  zoom: 100,
  trimMargins: true,
};
type View = typeof initial;
const names = new Intl.DisplayNames(["en"], { type: "language" });

function Passage({
  data,
  view,
  change,
}: {
  data: PreparedPage;
  view: View;
  change: (patch: Partial<View>) => void;
}) {
  const { isSignedIn } = useAuth();
  const clerk = useClerk();
  const { layout, alignment, paragraphs } = data;
  const { doc, n, src, tgt, fixed, zoom } = view;
  const m = useMessages();
  const [swapped, setSwapped] = useState(false);
  const [expanded, setExpanded] = useState<ReaderPane | null>(null);
  const [blur, setBlur] = useState(false);
  const [mode, setMode] = useState<BlurMode>("word");
  const page = useMemo<SavedPage>(
    () => ({
      id: n,
      pageNumber: n,
      sectionId: null,
      sectionPageIndex: null,
      srcText: layout.regions
        .filter((r) => r.kind === "text")
        .map((r) => r.text)
        .join("\n\n"),
      blocks: layout.regions.map((r, i) => ({
        id: i + 1,
        blockIndex: i,
        tag: "p",
        blockType: r.kind === "text" ? "text" : "image",
        display: r.kind === "text" ? { runs: r.runs } : null,
        text: r.kind === "text" ? r.text : null,
        documentImageId: r.kind === "text" ? null : i + 1,
        alt: r.kind === "formula" ? "Original equation" : r.kind === "table" ? "Original table" : "PDF illustration",
      })),
    }),
    [n, layout]
  );
  const session = useMemo(
    () =>
      alignment
        ? makeReaderSession({
            srcText: page.srcText,
            tgtText: paragraphs
              .map((p) => p.sentences.map((s) => s.target).join(" "))
              .join("\n\n"),
            alignment,
          })
        : page.srcText
          ? null
          : makeEmptyReaderSession(),
    [page, alignment, paragraphs]
  );
  const reference = swapped ? alignment?.tgt : alignment?.src;
  const initiallyBlurred = useMemo(
    () => new Set(reference?.words.keys()),
    [reference]
  );
  const [reveal, setReveal] = useState<{
    base: Set<number>;
    hidden: Set<number>;
  }>();
  const blurredSource =
    reveal?.base === initiallyBlurred ? reveal.hidden : initiallyBlurred;
  function setBlurredSource(update: React.SetStateAction<Set<number>>) {
    setReveal((previous) => ({
      base: initiallyBlurred,
      hidden:
        typeof update === "function"
          ? update(
              previous?.base === initiallyBlurred
                ? previous.hidden
                : initiallyBlurred
            )
          : update,
    }));
  }
  const translation = useMemo(
    () =>
      paragraphs.length
        ? {
            sourceText: page.srcText,
            targetText: paragraphs
              .map((p) => p.sentences.map((s) => s.target).join(" "))
              .join("\n\n"),
            paragraphs: paragraphs.map((p) => ({
              parId: p.par_id,
              sentences: p.sentences.map((s) => ({
                sentId: s.sent_id,
                source: s.source,
                target: s.target,
              })),
            })),
          }
        : null,
    [paragraphs, page]
  );
  const interaction = useReaderInteraction({
    session,
    isSwapped: swapped,
    srcLang: src,
    tgtLang: tgt,
    documentId: null,
    pageId: null,
    sourceBlurEnabled: blur,
    blurredSource,
    setBlurredSource,
    updateCachedUi: () => {},
  });
  const positioned = fixed && (!!layout.background || !page.srcText);
  const container = useRef<HTMLDivElement>(null);
  useEffect(() => {
    container.current
      ?.querySelector<HTMLElement>("[data-note] [data-held-word]")
      ?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [positioned]);
  function go(index: number) {
    change({ n: Math.min(doc.count, Math.max(1, index + 1)) });
  }
  return (
    <PdfContext.Provider
      value={{
        layout,
        positioned,
        zoom,
        trimMargins: view.trimMargins,
      }}
    >
      {fixed && !positioned && (
        <p className={css.hint}>This page opens in reflow to keep the text readable.</p>
      )}
      {!page.srcText && (
        <p className={css.hint}>This page contains artwork only.</p>
      )}
      {!session && (
        <p role="status" className={css.hint}>
          {translation ? "Aligning words…" : "Translating page…"}
        </p>
      )}
      <div ref={container} className={css.reader}>
        <ReaderShell
          srcLang={src}
          tgtLang={tgt}
          srcLangReady
          langLabels={m.langs}
          isSwapped={swapped}
          expandedPane={expanded}
          setExpandedPane={setExpanded}
          onSwapSides={() => {
            setSwapped(!swapped);
          }}
          documentId={null}
          currentPage={page}
          documentImages={[]}
          session={session}
          loading={false}
          checkingSaved={false}
          loadingStage={
            session ? null : translation ? "aligning" : "translating"
          }
          translation={translation}
          pageIndex={n - 1}
          pageCount={doc.count}
          onSelectPage={go}
          onPrevPage={() => go(n - 2)}
          onNextPage={() => go(n)}
          blurMode={mode}
          onBlurModeChange={setMode}
          sourceBlurEnabled={blur}
          onSourceBlurEnabledChange={setBlur}
          interaction={{ ...interaction, blurredSource, setBlurredSource,
            onTargetWordClick: isSignedIn ? interaction.onTargetWordClick : () =>
              clerk.openSignIn({forceRedirectUrl: "/pdf-demo", signUpForceRedirectUrl: "/pdf-demo"}),
          }}
          msgs={m.reader}
        />
      </div>
      <details className={css.original}>
        <summary>Original PDF page</summary>
        {doc.id === sample.id && (
          <a className="underline" href="/pdf-demo/field-notes.pdf" download>
            Download example PDF
          </a>
        )}
        <Image
          unoptimized
          width={layout.width}
          height={layout.height}
          src={layout.original}
          alt={`Original page ${n}`}
        />
      </details>
    </PdfContext.Provider>
  );
}

export default function PdfDemo() {
  const { isSignedIn } = useAuth();
  const clerk = useClerk();
  const { pageStyle, preference, choosePageStyle } = useReaderPageStyle();
  const [view, setView] = useState(initial);
  const [ready, setReady] = useState(false);
  const [loaded, setLoaded] = useState<{ key: string; data: PreparedPage }>();
  const [status, setStatus] = useState("Opening page…");
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  const [uploading, setUploading] = useState(false);
  const { doc, n, src, tgt, fixed, zoom } = view;
  const key = JSON.stringify([doc.id, n, src, tgt]);
  function change(patch: Partial<View>) {
    setView((v) => ({ ...v, ...patch }));
  }
  useEffect(() => {
    try {
      const raw = JSON.parse(
        localStorage.getItem(resumeKey) ?? "null"
      ) as View | null;
      if (
        raw?.doc &&
        (raw.doc.id === sample.id || /^[a-f0-9]{64}$/.test(raw.doc.id)) &&
        Number.isInteger(raw.n) &&
        raw.n >= 1 &&
        raw.n <= raw.doc.count &&
        PDF_LANGS.some((l) => l === raw.src) &&
        PDF_LANGS.some((l) => l === raw.tgt)
      )
        setView({ ...initial, ...raw });
    } catch {}
    setReady(true);
  }, []);
  useEffect(() => {
    if (ready)
      try {
        localStorage.setItem(resumeKey, JSON.stringify(view));
      } catch {}
  }, [ready, view]);
  useEffect(() => {
    if (!ready) return;
    const ctl = new AbortController();
    setError("");
    setStatus("Opening page…");
    prepare(doc, n, src, tgt, ctl.signal, (msg, preview) => {
      if (ctl.signal.aborted) return;
      setStatus(msg);
      if (preview) setLoaded({ key, data: preview });
    })
      .then((data) => {
        if (!ctl.signal.aborted) setLoaded({ key, data });
      })
      .catch((e) => {
        if (!ctl.signal.aborted) setError(e.message);
      });
    return () => ctl.abort();
  }, [ready, doc, n, src, tgt, key, attempt]);
  async function upload(file: File) {
    if (file.size > 20 * 1024 * 1024) {
      setError("Choose a PDF of 20 MiB or less.");
      return;
    }
    setUploading(true);
    setError("");
    try {
      const body = new FormData();
      body.set("file", file);
      const document = await json<PdfDocument>("/api/pdf-demo", {
        method: "POST",
        body,
      });
      change({ doc: document, n: 1 });
      retry((v) => v + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }
  return (
    <section
      data-page-style={pageStyle}
      className={css.main}
      aria-label="PDF reader"
    >
      <header className={css.toolbar}>
        <h1>{doc.name}</h1>
        <select
          value={preference}
          aria-label="Reader page color"
          onChange={(e) =>
            choosePageStyle(e.target.value as ReaderPageStylePreference)
          }
        >
          <option value="followApp">App theme</option>
          <option value="paper">Paper</option>
          <option value="softWhite">Soft white</option>
          <option value="dark">Dark</option>
        </select>
        <PdfSettings fixed={fixed} zoom={zoom} inert={false} pageStyle={pageStyle}
          available={loaded?.key===key && (!!loaded.data.layout.background || !loaded.data.layout.regions.some(r=>r.kind==="text"))}
          trimMargins={view.trimMargins} onTrimMargins={trimMargins=>change({trimMargins})}
          onFixed={fixed=>change({fixed})} onZoom={zoom=>change({zoom})}/>
        <div className={css.tools}>
          {(["src", "tgt"] as const).map((k) => (
            <select
              key={k}
              aria-label={
                k === "src" ? "Source language" : "Translation language"
              }
              value={view[k]}
              onChange={(e) => {
                if (!isSignedIn) {
                  clerk.openSignIn({forceRedirectUrl: "/pdf-demo", signUpForceRedirectUrl: "/pdf-demo"});
                  return;
                }
                const other = k === "src" ? "tgt" : "src";
                change({
                  [k]: e.target.value,
                  [other]:
                    view[other] === e.target.value ? view[k] : view[other],
                });
              }}
            >
              {PDF_LANGS.map((l) => (
                <option key={l} value={l}>
                  {names.of(l)}
                </option>
              ))}
            </select>
          ))}
          {!isSignedIn ? (
            <SignInButton mode="modal" forceRedirectUrl="/pdf-demo" signUpForceRedirectUrl="/pdf-demo">
              <button className={css.upload}>Sign in to upload a PDF</button>
            </SignInButton>
          ) : <label className={css.upload}>
            {uploading ? "Uploading…" : "Upload PDF"}
            <input
              type="file"
              disabled={uploading}
              accept=".pdf,application/pdf"
              aria-label="Upload PDF"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void upload(file);
              }}
            />
          </label>}
          {doc.id !== sample.id && (
            <button onClick={() => setView(initial)}>Open example</button>
          )}
        </div>
      </header>
      {doc.id === sample.id && (
        <p className={css.hint}>
          Select a word to read its definition beneath the line. Open page two
          and reload to resume there.
        </p>
      )}
      {error && (
        <p role="alert" className={css.hint}>
          {error}{" "}
          <button
            onClick={() => {
              setError("");
              retry((v) => v + 1);
            }}
          >
            Retry
          </button>
        </p>
      )}
      {loaded?.key === key ? (
        <Passage key={key} data={loaded.data} view={view} change={change} />
      ) : (
        !error && (
          <p className={css.hint} role="status">
            {status}
          </p>
        )
      )}
    </section>
  );
}
