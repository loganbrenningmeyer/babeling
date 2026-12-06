import type { ReactNode } from "react";
import { palette } from "@/lib/palette";

type Slots = {
  children?: ReactNode;
  content?: { left: ReactNode; right: ReactNode };
  className?: string;
};

function PaperBackdrop({ art, children, content, className = "" }: Slots & { art: ReactNode }) {
  const standalone = children == null && !content;
  const svg = <svg aria-hidden="true" viewBox="0 0 320 160" preserveAspectRatio="none"
    className={`pointer-events-none absolute inset-0 -z-10 block h-full w-full ${standalone ? className : ""}`}>{art}</svg>;
  if (standalone) return svg;
  return <div className={`relative isolate inline-grid max-w-full items-baseline ${content ? "grid-cols-2" : ""} ${className}`}>
    {svg}
    {children != null && <div className="col-span-full min-w-0 px-[1em] py-[.65em]">{children}</div>}
    {content && <>
      <div className="min-w-0 px-[1em] py-[.65em]">{content.left}</div>
      <div className="min-w-0 px-[1em] py-[.65em]">{content.right}</div>
    </>}
  </div>;
}

function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, value));
}

export function CutTicket({ cut = 22, notch = 10, color = palette.ochre, ...slots }: Slots & {
  cut?: number; notch?: number; color?: string;
}) {
  const corner = clamp(cut, 0, 55);
  const bite = clamp(notch, 0, 30);
  return <PaperBackdrop {...slots} art={<path fill={color} d={`M5 ${17 + corner} L${12 + corner} 12 L174 7 L312 11 L308 63 L${308 - bite} 80 L311 96 L306 ${145 - corner} L${306 - corner} 145 L141 153 L11 147 Z`} />} />;
}

/** A pennant folded back on itself in silhouette. */
export function ForkedPennant({ fork = 33, lift = 18, color = palette.vermilion, ...slots }: Slots & {
  fork?: number; lift?: number; color?: string;
}) {
  const bite = clamp(fork, 0, 48);
  const rise = clamp(lift, 0, 32);
  return <PaperBackdrop {...slots} art={<path fill={color}
    d={`M5 ${40 - rise} L91 27 L105 5 L311 19 L${311 - bite} 78 L315 133 L228 127 L209 152 L9 ${133 + rise / 2} L21 82 Z`} />} />;
}

type TwoColors = { color?: string; secondColor?: string };

/** Two pieces share a reverse-tapered dovetail cut. */
export function Dovetail({ depth = 25, flare = 12, color = palette.deepBlue, secondColor = palette.ochre, ...slots }: Slots & TwoColors & {
  depth?: number; flare?: number;
}) {
  const tip = 160 + clamp(depth, 6, 34);
  const lip = clamp(flare, 0, 18);
  const joint = `M154 9 L155 55 L${tip} ${55 - lip} L${tip - 2} ${100 + lip} L154 99 L151 151`;
  return <PaperBackdrop {...slots} art={<>
    <path fill={secondColor} d={`${joint} L311 143 L315 16 Z`} />
    <path fill={color} d={`${joint} L5 144 L10 15 Z`} />
  </>} />;
}

/** Two broad ribbons cross twice. The upper crossing reverses the overlap. */
export function WovenBands({ overlap = 26, tilt = 9, color = palette.vermilion, secondColor = palette.paperIndexBlue, ...slots }: Slots & TwoColors & {
  overlap?: number; tilt?: number;
}) {
  const reach = clamp(overlap, 12, 44);
  const skew = clamp(tilt, 0, 16);
  const upper = `M5 ${16 + skew} L${160 + reach} 8 L${160 + reach - 8} 82 L6 91 Z`;
  return <PaperBackdrop {...slots} art={<>
    <path fill={color} d={`M6 33 L148 20 L${160 + reach} 146 L13 152 Z`} />
    <path fill={secondColor} d={`M${160 - reach} 18 L306 10 L315 130 L${160 - reach + 7} ${153 - skew} Z`} />
    <path fill={color} d={upper} />
  </>} />;
}
