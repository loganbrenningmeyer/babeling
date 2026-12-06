"use client";

import { LanguagePhrase } from "./LanguagePhrase";
import { BrokenSeam } from "@/components/BrokenSeam";
import { palette } from "@/lib/palette";
import { useMessages } from "@/app/hooks/useMessages";

export function LanguageSeam({ srcLang, tgtLang, onSourceChange, onTargetChange, showPaper = true }: {
  showPaper?: boolean;
  srcLang: string;
  tgtLang: string;
  onSourceChange: (lang: string) => void;
  onTargetChange: (lang: string) => void;
}) {
  const m = useMessages();


  return (
    <BrokenSeam
      leftColor={showPaper ? palette.paperIndexBlue : "transparent"}
      rightColor={showPaper ? palette.ochre : "transparent"}
      seamColor={showPaper ? palette.paper : "transparent"}
      autoShiftPx={8}
      offset={3}
      warp={50}
      breakHeight={35}
      gap={5}
      content={{
        left: <span className={showPaper ? "text-paper" : "text-ink"}><LanguagePhrase phrase={m.upload.sourceLang} value={srcLang} other={tgtLang} onChange={onSourceChange} /></span>,
        right: <LanguagePhrase phrase={m.upload.targetLang} value={tgtLang} other={srcLang} onChange={onTargetChange} />,
      }}
    />
  );
}
