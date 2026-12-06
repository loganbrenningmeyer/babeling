"use client";

import { useId, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import { getLangColors } from "@/lib/langs";

export function ReadingShelf({ heading, language, count, collapsible, action, children }: {
  heading: string;
  language: string;
  count: string;
  collapsible: boolean;
  action?: ReactNode;
  children: ReactNode;
}) {
  const panelId = useId();
  const [collapsed, setCollapsed] = useState(false);
  const closed = collapsible && collapsed;

  return (
    <section className="mb-6">
      <div className={`flex items-center gap-3 border-t pt-3 ${collapsible ? "mb-1.5" : "mb-3"}`}>
        <h2 className="flex min-w-0 items-center gap-2.5 font-reading text-2xl">
          <span aria-hidden="true" className={`h-[1em] shrink-0 border-l-4 border-current ${getLangColors(language)?.text ?? "text-border-strong"}`} />
          <span>{heading}</span>
        </h2>
        {!closed && action}
        {collapsible ? (
          <button type="button" aria-label={`${heading}, ${count}`} aria-expanded={!closed} aria-controls={panelId}
            onClick={() => setCollapsed(value => !value)}
            className={`whitespace-nowrap font-folio text-[11px] text-muted-foreground group -my-0.5 ms-auto inline-flex min-h-9 shrink-0 cursor-pointer items-center gap-1.5 px-1 focus-visible:outline-2 focus-visible:outline-index-blue`}>
            <span className="decoration-1 underline-offset-4 group-hover:underline group-focus-visible:underline">{count}</span>
            <ChevronDown size={14} aria-hidden="true" className="group-aria-[expanded=false]:-rotate-90 rtl:group-aria-[expanded=false]:rotate-90 motion-safe:transition-transform motion-safe:duration-200" />
          </button>
        ) : (
          <span className={`whitespace-nowrap font-folio text-[11px] text-muted-foreground ms-auto shrink-0 text-end`} role="status">{count}</span>
        )}
      </div>
      {collapsible ? (
        <div id={panelId} inert={closed}
          className={`grid motion-safe:transition-[grid-template-rows] motion-safe:duration-200 ${closed ? "grid-rows-[0fr]" : "grid-rows-[1fr]"}`}>
          <div className="min-h-0 min-w-0 overflow-hidden has-[button[aria-expanded=true]]:overflow-visible">
            {/* Keep the top of each bookmark inside the animated clipping area. */}
            <div className="pt-1.5">{children}</div>
          </div>
        </div>
      ) : children}
    </section>
  );
}
