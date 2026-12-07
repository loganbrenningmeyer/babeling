import type { CSSProperties } from "react";
import type { EpubDisplay, EpubRun } from "../../types/document";

function compact(value: string) {
  return value.replace(/\s/gu, "");
}

export function runStyle(run?: EpubRun): CSSProperties | undefined {
  if (!run) return undefined;
  return {
    fontStyle: run.italic ? "italic" : undefined,
    fontWeight: run.bold ? 700 : undefined,
  };
}

export function indentStyle(indent?: number): CSSProperties | undefined {
  return indent ? { marginInlineStart: `min(${indent}em, 22%)` } : undefined;
}

// Index presentation separately from words/spaces, which pronunciation and alignment consume.
export function tokenPresentation(words: string[], spaces: string[], runs?: EpubRun[]) {
  if (!runs?.length || compact(words.join("")) !== compact(runs.map(r => r.text).join(""))) return;
  const styles: (EpubRun | undefined)[] = [];
  const indents: (number | undefined)[] = [];
  const displaySpaces = [...spaces];
  let runIndex = 0;
  let runStart = 0;
  let end = compact(runs[0].text).length;
  let offset = 0;
  words.forEach((word, i) => {
    while (offset >= end && runIndex + 1 < runs.length) {
      runStart = end;
      end += compact(runs[++runIndex].text).length;
    }
    const run = runs[runIndex];
    styles.push(run);
    if (offset === runStart) {
      if (i && run.breaks) displaySpaces[i - 1] = "\n".repeat(run.breaks);
      indents[i] = run.indent;
    }
    offset += compact(word).length;
  });
  return { styles, indents, displaySpaces };
}

export function PreviewRuns({ text, display }: { text: string; display?: EpubDisplay | null }) {
  const runs = display?.runs;
  if (!runs || compact(runs.map(r => r.text).join("")) !== compact(text)) return <>{text}</>;
  return <>{runs.map((run, i) => <span key={i}>
    {i > 0 && (run.breaks ? "\n".repeat(run.breaks) : " ")}
    <span style={{ ...runStyle(run), ...indentStyle(run.indent) }}>{run.text}</span>
  </span>)}</>;
}
