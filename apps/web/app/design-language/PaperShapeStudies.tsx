"use client";

import { useState } from "react";
import { CutTicket, ForkedPennant, Dovetail, WovenBands } from "@/components/PaperShapes";
import { palette } from "@/lib/palette";

const colors = { ochre: palette.ochre, printBlue: palette.printBlue, deepBlue: palette.deepBlue, vermilion: palette.vermilion, ink: palette.ink };
type Color = keyof typeof colors;
const studies = [
  { name: "CutTicket", title: "Cut ticket", sample: "Field notes", controls: [["cut", "Corner cut", 0, 55, 22], ["notch", "Side notch", 0, 30, 10]], color: "ochre" },
  { name: "ForkedPennant", title: "Forked pennant", sample: "Dispatches", controls: [["fork", "Fork depth", 0, 48, 33], ["lift", "Lift", 0, 32, 18]], color: "vermilion" },
  { name: "Dovetail", title: "Dovetail", sample: ["Volume", "Index"], controls: [["depth", "Joint depth", 6, 34, 25], ["flare", "Flare", 0, 18, 12]], color: "deepBlue", secondColor: "ochre" },
  { name: "WovenBands", title: "Woven bands", sample: ["Verse", "Prose"], controls: [["overlap", "Overlap", 12, 44, 26], ["tilt", "Tilt", 0, 16, 9]], color: "vermilion", secondColor: "printBlue" },
] as const;

function ShapeStudy({ study, showPaper }: { study: typeof studies[number]; showPaper: boolean }) {
  const [first, setFirst] = useState<number>(study.controls[0][4]);
  const [second, setSecond] = useState<number>(study.controls[1][4]);
  const [tone, setTone] = useState<Color>(study.color);
  const split = "secondColor" in study;
  const [secondTone, setSecondTone] = useState<Color>(split ? study.secondColor : "ink");
  const color = showPaper ? colors[tone] : "transparent";
  const secondColor = showPaper ? colors[secondTone] : "transparent";
  function label(text: string, fill: Color) {
    return <span className={showPaper && fill !== "ochre" ? "text-paper" : "text-ink"}>{text}</span>;
  }
  const content = split ? { left: label(study.sample[0], tone), right: label(study.sample[1], secondTone) } : undefined;
  const config = `${study.controls[0][0]}={${first}} ${study.controls[1][0]}={${second}} color={palette.${tone}}`;
  const snippet = split
    ? `<${study.name} ${config} secondColor={palette.${secondTone}} content={{ left: leftElement, right: rightElement }} />`
    : `<${study.name} ${config}>{heading}</${study.name}>`;

  return <section className="min-w-0">
    <h4 className="mb-2 font-medium">{study.title}</h4>
    <div className="flex min-h-40 items-center justify-center bg-paper px-2 py-4 font-sans text-[clamp(1.35rem,3vw,2.4rem)] leading-none font-[650] tracking-[-.06em]">
      {study.name === "CutTicket" && <CutTicket cut={first} notch={second} color={color}>{label(study.sample, tone)}</CutTicket>}
      {study.name === "ForkedPennant" && <ForkedPennant fork={first} lift={second} color={color}>{label(study.sample, tone)}</ForkedPennant>}
      {study.name === "Dovetail" && <Dovetail depth={first} flare={second} color={color} secondColor={secondColor} content={content} />}
      {study.name === "WovenBands" && <WovenBands overlap={first} tilt={second} color={color} secondColor={secondColor} content={content} />}
    </div>
    <div className="mt-3 grid gap-2">
      {study.controls.map(([key, label, min, max], i) => <label key={key} className="grid grid-cols-[6.25rem_1fr_2ch] items-center gap-2 text-sm">
        {label}<input type="range" min={min} max={max} value={i === 0 ? first : second}
          aria-label={study.title + " " + label} className="min-w-0 w-full accent-index-blue"
          onChange={e => (i === 0 ? setFirst : setSecond)(e.currentTarget.valueAsNumber)} />
        <span className="text-right font-mono text-xs">{i === 0 ? first : second}</span>
      </label>)}
      {(split ? ["Main color", "Second color"] : ["Main color"]).map((name, i) =>
        <label key={name} className="flex items-center justify-between gap-2 text-sm">{name}
          <select value={i === 0 ? tone : secondTone} onChange={e => (i === 0 ? setTone : setSecondTone)(e.target.value as Color)} className="border border-border bg-background px-2 py-1">
            {Object.keys(colors).map(key => <option key={key}>{key}</option>)}
          </select>
        </label>)}
    </div>
    <code className="mt-3 block break-words border-t border-border pt-2 text-xs text-muted-foreground">
      {snippet}
    </code>
  </section>;
}

export function PaperShapeStudies({ showPaper }: { showPaper: boolean }) {
  return <section id="paper-shapes" className="mt-8">
    <h3 className="text-lg font-semibold">Adjustable text backdrops</h3>
    <p className="mt-1 mb-4 text-sm text-muted-foreground">Import these backgrounds from <code>@/components/PaperShapes</code>. Pass a heading or control as children to span the shape. For two elements on the same row, use <code>{"content={{ left, right }}"}</code>.</p>
    <div className="grid gap-x-5 gap-y-8 md:grid-cols-2">
      {studies.map(study => <ShapeStudy key={study.name} study={study} showPaper={showPaper} />)}
    </div>
  </section>;
}
