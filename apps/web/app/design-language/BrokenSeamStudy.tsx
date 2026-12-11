"use client";

import { palette } from "@/lib/palette";

import { useState } from "react";
import { BrokenSeam } from "@/components/BrokenSeam";

import { LanguageSeam } from "@/app/components/LanguageSeam";
import { ConnectedLanguageStudy } from "./ConnectedLanguageStudy";

const controls = [
  { key: "position", label: "Seam position", min: 52, max: 80 },
  { key: "breakHeight", label: "Break height", min: 12, max: 86 },
  { key: "offset", label: "Sideways step", min: -14, max: 16 },
  { key: "gap", label: "Seam gap", min: 0, max: 16 },
  { key: "warp", label: "Warp", min: 0, max: 100 },
] as const;

export function BrokenSeamStudy({ showPaper }: { showPaper: boolean }) {
  const [source, setSource] = useState("en");
  const [target, setTarget] = useState("es");
  const [shape, setShape] = useState({ position: 68, breakHeight: 46, offset: 8, gap: 3, warp: 25 });
  return <section id="broken-seam" className="mt-8 scroll-mt-4">
    <h3 id="random-cut-paper" className="mb-3 text-lg font-semibold">Two-color broken seam</h3>
    <div className="relative isolate flex min-h-36 items-center overflow-hidden bg-paper px-[7%] py-8 sm:min-h-52"
      style={{ color: showPaper ? palette.paper : palette.ink }}>
      {showPaper && <BrokenSeam {...shape} />}
      <div className="font-sans text-[clamp(2rem,6vw,4.75rem)] leading-[.87] font-[650] tracking-[-.07em]">Weather<br />notes</div>
    </div>
    <div className="mt-4 grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
      {controls.map(({ key, label, min, max }) => {
        const unit = key === "gap" ? "pixels" : "percent";
        const update = (value: number) => setShape(prev => ({ ...prev, [key]: value }));
        return <div key={key}>
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor={`seam-${key}`} className="text-sm">{label}</label>
            <span className="font-mono text-xs">
              <input type="number" aria-label={`${label} in ${unit}`} min={min} max={max}
                key={`${key}-${shape[key]}`} defaultValue={shape[key]}
                onBlur={event => {
                  const input = event.currentTarget;
                  const value = input.valueAsNumber;
                  const next = Number.isFinite(value) ? Math.min(max, Math.max(min, Math.round(value))) : shape[key];
                  input.value = String(next);
                  update(next);
                }}
                onKeyDown={event => { if (event.key === "Enter") event.currentTarget.blur(); }}
                className="w-12 border-b border-border text-center" /> {key === "gap" ? "px" : "%"}
            </span>
          </div>
          <input id={`seam-${key}`} type="range" min={min} max={max} value={shape[key]}
            aria-valuetext={`${shape[key]} ${unit}`} onChange={event => update(event.currentTarget.valueAsNumber)}
            className="mt-2 w-full cursor-pointer accent-index-blue" />
        </div>;
      })}
    </div>
    <h4 className="mt-6 mb-2 font-medium">Split language selector study</h4>
    <div className="bg-paper font-sans text-[24px] leading-8 text-ink">
      <LanguageSeam showPaper={showPaper} srcLang={source} tgtLang={target} onSourceChange={setSource} onTargetChange={setTarget} />
    </div>
    <p className="mt-2 text-sm text-muted-foreground">Each dropdown occupies its own content slot. The seam follows their boundary with an 8px shift toward the target language.</p>
    <ConnectedLanguageStudy showPaper={showPaper} />
  </section>;
}
