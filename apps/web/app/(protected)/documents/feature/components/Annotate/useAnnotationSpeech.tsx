import { useMemo, Fragment, type ReactNode } from "react";
import { splitAnnotationExample } from "@/lib/annotationExample";
import { splitWordPunctuation } from "@/lib/textClusters";
import { useSpokenPassage } from "../HoverText/useSpokenPassage";

export function useAnnotationSpeech(text: string, markedExample = false) {
  const { spoken, observePassage } = useSpokenPassage();
  const tokens = useMemo(() => {
    const parts = markedExample ? splitAnnotationExample(text) : [text];
    const tokens: { text: string; start: number; end: number; bold: boolean }[] = [];
    let offset = 0;
    for (const [index, part] of parts.entries()) {
      for (const value of part.match(/\s+|\S+/gu) ?? []) {
        tokens.push({ text: value, start: offset, end: offset + value.length - 1, bold: index % 2 === 1 });
        offset += value.length;
      }
    }
    return tokens;
  }, [text, markedExample]);
  const cue = spoken?.cue;
  const words = tokens.filter(token => token.text.trim());
  return {
    cue,
    sentence: tokens.map(token => token.text).join("").trim(),
    observe: words.length ? observePassage(words) : undefined,
    content: tokens.map((token, index) => {
      let content: ReactNode = token.text;
      if (cue && token.start >= cue.first && token.start <= cue.last) {
        const { beforeWord, wordText, afterWord } = splitWordPunctuation(token.text, tokens[index + 1]?.text);
        if (wordText) {
          content = (
            <>
              {beforeWord}
              <span data-speaking className="bg-index-blue/[0.14] dark:bg-index-blue/20">{wordText}</span>
              {afterWord}
            </>
          );
        }
      }
      return token.bold
        ? <strong key={token.start}>{content}</strong>
        : <Fragment key={token.start}>{content}</Fragment>;
    }),
  };
}
