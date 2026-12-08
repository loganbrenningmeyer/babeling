"use client";

import { useEffect, useRef, useState } from "react";
import caption from "@/app/components/ReadingCaption.module.css";

export function TileTitle({ title }: { title: string }) {
  const measureRef = useRef<HTMLSpanElement>(null);
  const textRef = useRef<HTMLSpanElement>(null);
  const [lineBreak, setLineBreak] = useState(0);

  useEffect(() => {
    const measure = measureRef.current;
    const text = textRef.current?.firstChild;
    if (!measure || !text || !title) return;

    const observer = new ResizeObserver(() => {
      const lineHeight = parseFloat(getComputedStyle(measure).lineHeight);
      if (measure.offsetHeight <= lineHeight * 2) {
        setLineBreak(0);
        return;
      }

      // Measure the natural first line beside the language tag. The last line
      // can then use ordinary text-overflow, which keeps partial words.
      const range = document.createRange();
      range.setStart(text, 0);
      range.setEnd(text, 1);
      const firstLineBottom = range.getBoundingClientRect().bottom;
      let start = 1;
      let end = title.length;
      while (start < end) {
        const middle = Math.ceil((start + end) / 2);
        range.setEnd(text, middle);
        if (range.getBoundingClientRect().bottom <= firstLineBottom) start = middle;
        else end = middle - 1;
      }
      setLineBreak(start);
    });
    observer.observe(measure);
    return () => observer.disconnect();
  }, [title]);

  // WebKit puts the float on its own line inside a CSS line clamp.
  return (
    <>
      <span aria-hidden="true" className="pointer-events-none invisible absolute inset-0 overflow-hidden">
        <span ref={measureRef} className="block flow-root">
          <span className={caption.languageSpace} />
          <span ref={textRef}>{title}</span>
        </span>
      </span>
      {lineBreak ? (
        <span className="block" title={title}>
          <span className={`block ${caption.firstTitleLine}`}>{title.slice(0, lineBreak).trimEnd()}</span>
          <span className="block truncate">{title.slice(lineBreak).trimStart()}</span>
        </span>
      ) : (
        <span className="block max-h-[2lh] overflow-hidden" title={title}>
          <span aria-hidden="true" className={caption.languageSpace} />
          {title}
        </span>
      )}
    </>
  );
}
