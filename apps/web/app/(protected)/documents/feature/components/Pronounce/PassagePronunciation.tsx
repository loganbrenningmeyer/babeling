"use client";

import { Volume2 } from "lucide-react";
import type { ObserveDefinitionPassage } from "../HoverText/useSpokenPassage";
import { useMessages } from "@/app/hooks/useMessages";
import { useDefinitionPlayback } from "./DefinitionPlayback";

export function PassagePronunciation({ observePassage, sentence, paragraph, tgtLang }: {
  observePassage?: ObserveDefinitionPassage;
  sentence: string;
  paragraph: string;
  tgtLang: string;
}) {
  const { reader } = useMessages();
  const { player, wordIndex } = useDefinitionPlayback();
  const passages = { sentence, paragraph };

  return (
    <div role="group" aria-label={reader.listen.toggle}
      className="inline-flex max-w-full items-stretch overflow-hidden rounded-xl border border-border font-sans text-muted-foreground">
      <span className="flex flex-col items-center justify-center gap-0.5 border-e border-border bg-muted/30 px-2">
        <Volume2 aria-hidden="true" className="size-4" />
        {player.speed !== 1 && <span className="text-xs tabular-nums">{player.speed}×</span>}
      </span>
      <div className="grid">
        {(["sentence", "paragraph"] as const).map(scope => {
          const key = `${wordIndex}:${scope}`;
          const active = player.activeKey === key;
          return (
            <button
              key={scope}
              type="button"
              aria-pressed={active}
              disabled={!passages[scope]?.trim()}
              onClick={event => {
                event.stopPropagation();
                if (active) {
                  player.stop();
                } else {
                  void player.play(passages[scope], tgtLang, observePassage?.(scope), key);
                }
              }}
              className="min-h-6 cursor-pointer px-2.5 text-start text-xs font-medium leading-4 transition-colors
                last:border-t last:border-border hover:bg-muted/50 hover:text-foreground
                aria-pressed:bg-muted aria-pressed:text-foreground focus-visible:outline-2 focus-visible:-outline-offset-2
                focus-visible:outline-ring disabled:cursor-default disabled:opacity-50"
            >
              {reader.annotationCard[scope]}
            </button>
          );
        })}
      </div>
    </div>
  );
}
