"use client";

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { palette } from "@/lib/palette";

// Percentages of canvas width (position, offset) and height (breakHeight).
export function BrokenSeam({
  position, autoShiftPx = 0, breakHeight = 46, offset = 8, gap = 3, warp = 25,
  content, children, className,
  leftColor = palette.printBlue, rightColor = palette.ochre, seamColor = palette.paper,
}: {
  content?: { left: ReactNode; right: ReactNode };
  children?: ReactNode; // Full-width content, e.g. a heading.
  className?: string;
  leftColor?: string;
  rightColor?: string;
  seamColor?: string;
  position?: number;
  autoShiftPx?: number; // Shift the automatic split right (+) or left (−) in CSS pixels.
  breakHeight?: number;
  offset?: number;
  gap?: number; // Paper line width in CSS pixels.
  warp?: number; // 0 = square cuts, 100 = maximum skew.
}) {
  const container = useRef<HTMLDivElement>(null);
  const leftSlot = useRef<HTMLDivElement>(null);
  const [boundary, setBoundary] = useState(50);
  const autoSplit = Boolean(content) && position === undefined;
  useLayoutEffect(() => {
    const box = container.current;
    const left = leftSlot.current;
    if (!autoSplit || !box || !left) return;
    const measure = () => {
      const bounds = box.getBoundingClientRect();
      if (!bounds.width) return;
      const splitPx = left.getBoundingClientRect().right - bounds.left + autoShiftPx;
      setBoundary(100 * splitPx / bounds.width);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(box);
    observer.observe(left);
    return () => observer.disconnect();
  }, [autoSplit, autoShiftPx]);

  // Center the sideways step on the join between the two content cells.
  const x = (position ?? (content ? boundary - offset / 2 : 68)) * 5;
  const y = breakHeight * 1.6;
  const lowerX = x + offset * 5;
  // At 25% the cuts match the original paper shapes.
  const skew = Math.max(0, Math.min(100, warp)) / 25;
  const cut = `M${x} 3 L${x - 4 * skew} ${y} L${lowerX - 4 * skew} ${y + 3 * skew} L${lowerX - 9 * skew} 155`;
  const backdrop = <svg aria-hidden="true" viewBox="0 0 500 160" preserveAspectRatio="none" className={`pointer-events-none absolute inset-0 -z-10 block h-full w-full ${!content && children == null ? className ?? "" : ""}`}>
    <path d={`${cut} L3 ${155 + skew} L${3 + 2 * skew} ${3 + 5 * skew} Z`} fill={leftColor} />
    <path d={`${cut} L${496 - 3 * skew} ${155 - 3 * skew} L496 ${3 + 2 * skew} Z`} fill={rightColor} />
    <path d={cut} fill="none" stroke={seamColor} strokeWidth={Math.max(0, gap)} strokeLinejoin="miter" vectorEffect="non-scaling-stroke" />
  </svg>;

  if (!content && children == null) return backdrop;

  return <div ref={container} className={`relative isolate inline-grid max-w-full items-baseline ${className ?? ""}`}
    style={content ? { gridTemplateColumns: position === undefined ? "auto auto" : `${position}% minmax(0, 1fr)` } : undefined}>
    {backdrop}
    {children != null && <div className="col-span-full min-w-0">{children}</div>}
    {content && <>
      <div ref={leftSlot} className="min-w-0 px-[.85em] py-[.45em]">{content.left}</div>
      <div className="min-w-0 px-[.85em] py-[.45em]">{content.right}</div>
    </>}
  </div>;
}
