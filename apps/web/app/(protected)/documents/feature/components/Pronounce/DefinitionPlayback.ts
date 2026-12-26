"use client";

import { createContext, useContext } from "react";
import type { usePronunciation } from "@/app/hooks/usePronunciation";

export const DefinitionPlayback = createContext<{
  player: ReturnType<typeof usePronunciation>;
  wordIndex?: number;
  japaneseClips?: import("@/lib/japaneseClip").JapaneseClips;
} | null>(null);

export function useDefinitionPlayback() {
  const playback = useContext(DefinitionPlayback);
  if (!playback) throw new Error("Missing definition playback provider");
  return playback;
}
