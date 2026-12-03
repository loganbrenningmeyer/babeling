import { useState } from "react";
import type { ObservePronunciation } from "@/app/hooks/usePronunciation";
import { mapSpeechCues, type SpeechCue } from "@/lib/speechTiming";
import type { Cluster } from "@/lib/textClusters";

export type ObserveDefinitionPassage = (scope: "sentence" | "paragraph") => ObservePronunciation;

type SpokenPassage = { start: number; end: number; cue: SpeechCue | null };

export function useSpokenPassage() {
  const [spoken, setSpoken] = useState<SpokenPassage | null>(null);

  function observePassage(group: Cluster[], onFinish?: () => void): ObservePronunciation {
    return signal => {
      const start = group[0].start;
      const end = group[group.length - 1].end;
      let frame = 0;
      setSpoken({ start, end, cue: null });
      signal.addEventListener("abort", () => {
        cancelAnimationFrame(frame);
        setSpoken(null);
        onFinish?.();
      }, { once: true });

      return (audio, timings) => {
        const cues = mapSpeechCues(group, timings);
        let index = 0;
        let previousTime = 0;
        let previousCue: SpeechCue | null = null;
        function sync() {
          const time = audio.currentTime;
          if (time < previousTime) index = 0;
          previousTime = time;
          while (index < cues.length && cues[index].end <= time) index++;
          const cue = cues[index]?.start <= time ? cues[index] : null;
          if (cue !== previousCue) {
            previousCue = cue;
            setSpoken({ start, end, cue });
          }
          if (cues.length) frame = requestAnimationFrame(sync);
        }
        sync();
      };
    };
  }

  return { spoken, observePassage };
}
