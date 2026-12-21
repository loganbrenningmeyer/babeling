"use client";

import Image from "next/image";
import { useState, type ReactNode } from "react";
import { BookOpen, LoaderCircle, Opacity, PanelRight, ScanText, Volume2, VolumeOff, type LucideIcon } from "lucide-react";

import { InlineAnnotation } from "@/app/(protected)/documents/feature/components/Annotate/InlineAnnotation";
import { DefinitionPlayback } from "@/app/(protected)/documents/feature/components/Pronounce/DefinitionPlayback";
import { PlaybackRateSettings } from "@/app/(protected)/documents/feature/components/Pronounce/PlaybackRateSettings";
import { ParagraphGrid } from "@/app/(protected)/documents/feature/components/Reader/ParagraphGrid";
import { blurScopes, type BlurMode } from "@/app/(protected)/documents/feature/types/blur";
import { usePronunciation } from "@/app/hooks/usePronunciation";
import type { PlaybackSpeed } from "@/app/hooks/usePlaybackSpeed";
import type { UiLang } from "@/app/i18n/locales";
import { messages } from "@/app/i18n/messages";
import { ScopeControl } from "@/components/ScopeControl/ScopeControl";
import { ReaderFontPreviewProvider } from "@/components/UserPreferencesProvider";
import { LANG_COLOR_BY_CODE, type TextLang } from "@/types/langs";

import { setupCopy } from "./copy";
import { sampleAnnotation } from "./sampleAnnotations";
import { type SampleLang, hasInteractiveSample, makeSampleSession, sampleAudioClip, sampleBook, sampleText } from "./sampleReader";
import styles from "./ReadingSetupPreview.module.css";

type PreviewProps = { reading: TextLang; reference: TextLang | ""; locale: UiLang };

function PaneHeading({ code, label, locale, icon: Icon, tool }: {
  code: TextLang | "";
  label: string;
  locale: UiLang;
  icon: LucideIcon;
  tool?: ReactNode;
}) {
  return (
    <div className={styles.paneHeading} dir={locale === "ar" ? "rtl" : "ltr"}>
      <h3 className={styles.paneRole}><Icon size={17} aria-hidden="true" />{label}</h3>
      <div className={styles.paneTag}>
        {code && <span className={`${styles.paneLanguage} ${LANG_COLOR_BY_CODE[code].text}`} title={messages[locale].langs[code]}>{messages[locale].langs[code]}</span>}
        {tool}
      </div>
    </div>
  );
}

function PreviewHeadings({ reading, reference, locale, readingTool, referenceTool }: PreviewProps & {
  readingTool?: ReactNode;
  referenceTool?: ReactNode;
}) {
  return (
    <div className={styles.paneHeadings} dir="ltr">
      <PaneHeading code={reading} label={messages[locale].browse.readingLanguage} locale={locale} icon={BookOpen} tool={readingTool} />
      <PaneHeading code={reference} label={setupCopy[locale].reference} locale={locale} icon={PanelRight} tool={referenceTool} />
    </div>
  );
}

function InteractivePreview({ reading, reference, locale }: PreviewProps & { reading: SampleLang; reference: SampleLang }) {
  const [session] = useState(() => makeSampleSession(reading, reference));
  const [hovered, setHovered] = useState<{ pane: "reference" | "reading"; index: number } | null>(null);
  const [selected, setSelected] = useState<{ index: number; anchor: HTMLElement } | null>(null);
  const [blur, setBlur] = useState(false);
  const [blurMode, setBlurMode] = useState<BlurMode>("sentence");
  const [blurred, setBlurred] = useState(session.ui.blurredSource);
  const [listen, setListen] = useState(false);
  const [listenScope, setListenScope] = useState<BlurMode>("sentence");
  const [speed, setSpeed] = useState<PlaybackSpeed>(1);
  const [savedWords, setSavedWords] = useState(new Set<number>());
  const player = usePronunciation(sampleAudioClip, speed);
  const { align } = session.alignment;
  const m = messages[locale];
  const copy = setupCopy[locale];
  const referenceHighlights = hovered?.pane === "reading" ? align.tgtToSrc[hovered.index] ?? [] : hovered ? [hovered.index] : [];
  const readingHighlights = hovered?.pane === "reference" ? align.srcToTgt[hovered.index] ?? [] : hovered ? [hovered.index] : [];
  const selectedReference = selected ? align.tgtToSrc[selected.index] ?? [] : [];

  function closeDefinition() {
    selected?.anchor.focus({ preventScroll: true });
    setSelected(null);
    player.stop();
  }

  const entry = selected && sampleAnnotation(session, selected.index, selected.anchor.textContent ?? "", reading, reference);
  const annotation = selected && entry && (
    <InlineAnnotation key={selected.index} anchor={selected.anchor} loading={false}
      defineData={entry.definition} explainData={entry.usage} tgtLang={reading} referenceLang={reference}
      isBookmarked={savedWords.has(selected.index)} onToggleBookmark={() => {
        setSavedWords(previous => {
          const next = new Set(previous);
          if (next.has(selected.index)) next.delete(selected.index);
          else next.add(selected.index);
          return next;
        });
      }} onOpenChange={open => { if (!open) closeDefinition(); }} />
  );

  const ListenIcon = listen ? Volume2 : VolumeOff;

  return (
    <div className={styles.previewBody}>
      <PreviewHeadings reading={reading} reference={reference} locale={locale}
        readingTool={
          <ScopeControl
            scopes={blurScopes}
            icon={player.loading && listen ? <LoaderCircle aria-hidden="true" className="size-4 motion-safe:animate-spin" /> : <ListenIcon aria-hidden="true" className="size-4" />}
            enabled={listen} toggleLabel={m.reader.listen.toggle} toggleTitle={m.reader.listen.instruction}
            settingsLabel={m.reader.listen.settings} heading={m.reader.listen.heading}
            labels={m.reader.blurModeToggle} scope={listenScope} onScopeChange={value => {
              if (listen) player.stop();
              setListenScope(value);
            }}
            onToggle={() => {
              player.stop();
              setSelected(null);
              setHovered(null);
              setListen(!listen);
            }}>
            <PlaybackRateSettings label={m.reader.listen.speed} local={{ speed, setSpeed }} />
          </ScopeControl>
        }
        referenceTool={
          <ScopeControl
            scopes={blurScopes} mirrorOnMobile
            icon={blur ? <Opacity aria-hidden="true" className="size-4" /> : <ScanText aria-hidden="true" className="size-4" />}
            enabled={blur} toggleLabel={m.reader.footer.blur} toggleTitle={m.reader.footer.blurInstruction}
            settingsLabel={m.reader.footer.blurSettingsLabel} heading={m.reader.footer.blurHeading}
            labels={m.reader.blurModeToggle} scope={blurMode} onScopeChange={setBlurMode}
            onToggle={() => {
              setBlur(!blur);
              if (!blur) setBlurred(session.ui.blurredSource);
            }}
          />
        }
      />
      <DefinitionPlayback.Provider value={{ player, wordIndex: selected?.index }}>
        <ParagraphGrid
          className={styles.sampleGrid}
          session={session} sourceText={session.srcText} translation={null} translating={false}
          documentId={0} pageBlocks={[]} documentImages={[]} isSwapped={false} expandedPane={null}
          passageLanguages={{ study: reading, reference }} keyboardStudyWords
          hideHelp={blur} blurMode={blurMode} previewBlur
          blurredSource={blurred} setBlurredSource={setBlurred}
          sourceHighlightIndices={referenceHighlights} targetHighlightIndices={readingHighlights}
          sourceHighlightClassName={LANG_COLOR_BY_CODE[reference].highlight} targetHighlightClassName={LANG_COLOR_BY_CODE[reading].highlight}
          onSourceHover={index => setHovered(index === null ? null : { pane: "reference", index })}
          onTargetHover={index => setHovered(index === null ? null : { pane: "reading", index })}
          onTargetWordClick={(index, anchor) => {
            player.stop();
            setSelected({ index, anchor });
          }}
          onCloseAnnotation={closeDefinition} annotation={annotation}
          selectedIndex={selected?.index ?? null} selectedSourceIndices={selectedReference}
          listenScope={listen ? listenScope : null}
          onListen={(text, observe) => { void player.play(text, reading, observe); }}
        />
      </DefinitionPlayback.Provider>
      <footer className={styles.previewInstructions}>
        <p>{listen ? m.reader.listen.instruction : <>
          <span className={styles.pointerInstructions}>{copy.previewPointer}</span>
          <span className={styles.touchInstructions}>{copy.previewTouch}</span>
        </>}</p>
        <a href="/reading-setup-audio/credits.txt" target="_blank" rel="noreferrer">{copy.audioCredits}</a>
      </footer>
      {player.error && <p role="status" className={styles.previewHint}>{m.reader.listen.error}</p>}
    </div>
  );
}

export function SampleReaderPreview({ reading, reference, locale }: PreviewProps) {
  return (
    <section aria-labelledby="setup-preview-caption">
      <h2 id="setup-preview-caption" className={styles.previewLabel}>{setupCopy[locale].preview}</h2>
      <div className={styles.preview}>
        <header className={styles.previewHeader}>
          <Image src="/catalog-covers/alice-in-wonderland.webp" alt="" width={48} height={64} unoptimized
            className="h-16 w-12 shrink-0 self-start object-contain object-top" />
          <div className="min-w-0 wrap-anywhere">
            <h3 dir="auto" lang={reading} className="font-serif text-xl font-normal italic leading-[1.1]">{sampleBook.titles[reading]}</h3>
            <p className="mt-1 text-xs text-muted-foreground">{sampleBook.author}</p>
          </div>
        </header>
        {reference && hasInteractiveSample(reading) && hasInteractiveSample(reference) ? (
          <ReaderFontPreviewProvider uiLang={locale}>
            <InteractivePreview key={`${reading}/${reference}`} reading={reading} reference={reference} locale={locale} />
          </ReaderFontPreviewProvider>
        ) : (
          <div className={styles.previewBody}>
            <PreviewHeadings reading={reading} reference={reference} locale={locale} />
            <div className={styles.emptyPreview} dir="ltr">
              <p dir="auto" lang={reading} className={`${styles.passage} font-serif`}>{sampleText(reading)}</p>
              {reference
                ? <p dir="auto" lang={reference} className={`${styles.passage} font-serif`}>{sampleText(reference)}</p>
                : <p dir="auto" className={styles.previewHint}>{setupCopy[locale].chooseReference}</p>}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
