"use client";

import { useState } from "react";
import { Minus, Plus } from "lucide-react";
import reader from "@/app/(protected)/documents/feature/components/Reader/ReaderLayout.module.css";

function ProgressIndicator({ label, value }: { label: string; value: number }) {
  return <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={value}>
    <div className="mb-2 flex items-baseline justify-between gap-3">
      <span className="font-sans text-sm">{label}</span>
      <span className="font-mono text-sm font-semibold tabular-nums text-index-blue">{value}%</span>
    </div>
    <div className="h-1 w-full bg-border">
      <div className="h-full origin-left bg-index-blue motion-safe:transition-transform motion-safe:duration-150"
        style={{ transform: `scaleX(${value / 100})` }} />
    </div>
    <div aria-hidden="true" className="mt-0.5 flex justify-between">
      {[0, 25, 50, 75, 100].map(tick => <span key={tick} className="h-1 w-px bg-border" />)}
    </div>
  </div>;
}

export function ProgressExample() {
  const [amount, setAmount] = useState(40);
  const buttonStyle = `${reader.underlineControl} relative grid size-8 cursor-pointer place-items-center text-index-blue disabled:pointer-events-none disabled:opacity-35`;
  return <div className="w-full" id="progress-preview">
    <ProgressIndicator label="Completion" value={amount} />
    <div role="group" aria-label="Adjust preview value" className="mt-4 flex items-center gap-1 text-xs">
      <span className="mr-auto text-muted-foreground">Preview value</span>
      <button type="button" aria-label="Decrease by 10 percent" title="Decrease by 10 percent" disabled={amount === 0}
        className={buttonStyle} onClick={() => setAmount(value => Math.max(0, value - 10))}><Minus className="size-4" /></button>
      <button type="button" aria-label="Increase by 10 percent" title="Increase by 10 percent" disabled={amount === 100}
        className={buttonStyle} onClick={() => setAmount(value => Math.min(100, value + 10))}><Plus className="size-4" /></button>
    </div>
  </div>;
}
