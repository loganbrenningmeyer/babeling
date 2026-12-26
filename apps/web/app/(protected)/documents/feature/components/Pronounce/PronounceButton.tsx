"use client";

import { useContext } from "react";
import { isContentLanguage } from "@/types/languageOrder";
import { TEXT_LANGS } from "@/types/langs";
import { cn } from "@/lib/utils";
import { PronunciationIcon } from "./PronunciationIcon";
import { useMessages } from "@/app/hooks/useMessages";

import { usePronunciation, type ArabicReading, type ObservePronunciation } from "@/app/hooks/usePronunciation";
import { japaneseClip, type JapaneseClips } from "@/lib/japaneseClip";
import { DefinitionPlayback } from "./DefinitionPlayback";


type PronounceProps = {
  text: string;
  label: string;
  iconOnly?: boolean;
  observe?: ObservePronunciation;
  reading?: ArabicReading;
  tgtLang: string;
  className?: string;
  iconClassName?: string;
}


export function PronounceButton(props: PronounceProps) {
  const shared = useContext(DefinitionPlayback);
  if (props.tgtLang !== "ar" && isContentLanguage(props.tgtLang) && !TEXT_LANGS.includes(props.tgtLang)) return null;
  if (props.tgtLang === "ar" && !props.reading) return null;
  return shared
    ? <PronounceControl {...props} {...shared} fixedRate={1} />
    : <StandalonePronounceButton {...props} />;
}

function StandalonePronounceButton(props: PronounceProps) {
  const player = usePronunciation();
  const { busy, unavailable } = useMessages().reader.listen;
  return <><PronounceControl {...props} player={player} />
    {player.error && <span role="status" className="text-sm">{player.error === "busy" ? busy : unavailable}</span>}
  </>;
}

function PronounceControl({
  player,
  wordIndex,
  japaneseClips,
  fixedRate,
  text,
  label,
  iconOnly,
  observe,
  reading,
  tgtLang,
  className,
  iconClassName,
}: PronounceProps & { player: ReturnType<typeof usePronunciation>; wordIndex?: number; japaneseClips?: JapaneseClips; fixedRate?: 1 }) {
  const key = `${wordIndex}:word:${tgtLang}:${text}` + (reading ? `:${reading.source}` : "");
  const labels = useMessages().reader.annotationCard;
  const speed = fixedRate ?? player.speed;
  const active = player.activeKey === key;

  return (
    <button
      type="button"
      title={active ? labels.stopPronunciation : label}
      aria-label={active ? labels.stopPronunciation : speed === 1 ? label : `${label} · ${speed}×`}
      aria-pressed={active}
      onClick={(e) => {
        // Keep this control from triggering the card's own click handler.
        e.stopPropagation();
        if (active) player.stop();
        else void player.play(text, tgtLang, observe, key, fixedRate, true, reading, { japaneseUrl: tgtLang === "ja" ? japaneseClip(japaneseClips, wordIndex, text) : undefined });
      }}
      className={cn("inline-flex w-fit cursor-pointer items-center gap-2 rounded-2xl border border-border bg-transparent px-3 py-2 text-muted-foreground", className)}
    >
      <span className={iconOnly ? "sr-only" : undefined}>{label}</span>
      <PronunciationIcon active={active} className={iconClassName} />
      {speed !== 1 && <span className="text-xs tabular-nums">{speed}×</span>}
    </button>
  );
}
