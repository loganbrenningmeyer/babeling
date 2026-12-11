import { FormulaWord, pdfInk } from "./PdfLayout";
import { Fragment, type CSSProperties, type ReactNode } from "react";
import type { Cluster } from "@/lib/textClusters";
import type { EpubDisplay, EpubRun } from "../../types/document";

function compact(value: string) {
  return value.replace(/\s/gu, "");
}

export function runStyle(run?: EpubRun): CSSProperties | undefined {
  if (!run) return undefined;
  return {
    color: pdfInk(run.color),
    fontStyle: run.italic ? "italic" : undefined,
    fontWeight: run.bold ? 700 : undefined,
  };
}

export function indentStyle(indent?: EpubRun["indent"]): CSSProperties | undefined {
  if (!indent) return;
  const length = typeof indent === "number" ? `${indent}em` : indent;
  return { marginInlineStart: `min(${length}, 8em, 22%)` };
}

// Negative first-line indents need a matching inset so the line stays inside its pane.
export function firstLineStyle(indent?: string): CSSProperties | undefined {
  if (!indent) return;
  if (indent.startsWith("-")) {
    const inset = `min(${indent.slice(1)}, 22cqi)`;
    return { paddingInlineStart: inset, textIndent: `calc(0px - ${inset})` };
  }
  return { textIndent: `min(${indent === "0" ? "0px" : indent}, 22%)` };
}

type VerseLine = { start: number; end: number; run: EpubRun };

function lineWrapper(line: VerseLine, children: ReactNode) {
  return <span key={line.start} style={{
    display: "block",
    ...indentStyle(line.run.indent),
    ...firstLineStyle(line.run.lineIndent),
    marginBlockStart: line.run.breaks === 2 ? "1em" : undefined,
  }}>{children}</span>;
}

export function renderLines(lines: VerseLine[] | undefined, count: number,
  render: (start: number, end: number) => ReactNode) {
  return lines ? lines.map(line => lineWrapper(line, render(line.start, line.end))) : render(0, count);
}

function splitLines(count: number, lineAt: (index: number) => EpubRun | undefined) {
  const lines: VerseLine[] = [];
  for (let index = 0; index < count; index++) {
    const run = lineAt(index);
    if (!run) continue;
    if (lines.length) lines[lines.length - 1].end = index;
    lines.push({ start: index, end: count, run });
  }
  return lines;
}

export function clusterLines(clusters: Cluster[], presentation?: ReturnType<typeof tokenPresentation>) {
  if (!presentation?.lineStarts) return;
  return splitLines(clusters.length, i => presentation.lineStarts?.get(clusters[i].start));
}

// Index presentation separately from words/spaces, which pronunciation and alignment consume.
export function tokenPresentation(words: string[], spaces: string[], runs?: EpubRun[]) {
  if (!runs?.length || compact(words.join("")) !== compact(runs.map(r => r.text).join(""))) return;
  const styles: (EpubRun | undefined)[] = [];
  const indents: EpubRun["indent"][] = [];
  const displaySpaces = [...spaces];
  const lineStarts = runs.some(run => run.lineIndent) ? new Map<number, EpubRun>() : undefined;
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
      if (!i || run.breaks) lineStarts?.set(i, run);
      if (i && run.breaks) displaySpaces[i - 1] = "\n".repeat(run.breaks);
      indents[i] = run.indent;
    }
    offset += compact(word).length;
  });
  return { styles, indents, displaySpaces, lineStarts };
}

export function PreviewRuns({ text, display }: { text: string; display?: EpubDisplay | null }) {
  const runs = display?.runs;
  if (!runs || compact(runs.map(r => r.text).join("")) !== compact(text)) return <>{text.includes("BBLMATH") ? <FormulaWord text={text}/> : text}</>;
  const lines = runs.some(run => run.lineIndent)
    ? splitLines(runs.length, i => !i || runs[i].breaks ? runs[i] : undefined) : undefined;
  return <>{renderLines(lines, runs.length, (start, end) => runs.slice(start, end).map((run, i) =>
    <Fragment key={i}>
      {i > 0 && (run.breaks ? "\n".repeat(run.breaks) : " ")}
      <span style={{ ...runStyle(run), ...indentStyle(lines ? undefined : run.indent) }}>{run.text.includes("BBLMATH") ? <FormulaWord text={run.text}/> : run.text}</span>
    </Fragment>))}</>;
}
