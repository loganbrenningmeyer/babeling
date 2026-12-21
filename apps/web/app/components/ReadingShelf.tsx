"use client";

import { useId, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";
import { getLangColors } from "@/lib/langs";

export function ReadingShelf({ heading, headingClassName, headingDetails, language, count, inlineCount, collapsible, action, tools, children }: {
  heading: string;
  headingClassName?: string;
  headingDetails?: ReactNode;
  language: string;
  count: string;
  inlineCount?: boolean;
  collapsible: boolean;
  action?: ReactNode;
  tools?: ReactNode;
  children: ReactNode;
}) {
  const panelId = useId();
  const [collapsed, setCollapsed] = useState(false);
  const closed = collapsible && collapsed;
  const title = (
    <span className="flex min-w-0 items-center gap-2.5">
      <span aria-hidden="true" className={`shrink-0 border-l-4 border-current ${headingDetails ? "self-stretch" : "h-[1em]"} ${getLangColors(language)?.text ?? "text-border-strong"}`} />
      <span className="min-w-0">
        <span className={`block [overflow-wrap:anywhere] decoration-1 underline-offset-4 group-hover/shelf:underline group-focus-visible/shelf:underline ${headingClassName ?? ""}`}>
          {heading}
        </span>
        {headingDetails}
      </span>
    </span>
  );

  return (
    <section className="mb-6">
      <div data-shelf-heading="" className={`flex items-center gap-3 border-t pt-3 ${tools ? "flex-wrap gap-y-2" : ""} ${collapsible ? "mb-1.5" : "mb-3"}`}>
        <h2 className={`min-w-0 flex-1 type-shelf-title ${tools ? "basis-48" : ""}`}>
          {collapsible ? (
            <button type="button" aria-label={headingDetails ? undefined : `${heading}, ${count}`} aria-expanded={!closed} aria-controls={panelId}
              onClick={() => setCollapsed(value => !value)}
              className="group/shelf -my-0.5 flex min-h-9 w-full cursor-pointer items-center gap-2.5 text-start focus-visible:outline-2 focus-visible:outline-index-blue">
              {title}
              <span className={`inline-flex shrink-0 items-center gap-1.5 pe-1 type-metadata whitespace-nowrap text-muted-foreground ${inlineCount ? "" : "ms-auto"}`}>
                {count}
                <ChevronDown size={14} aria-hidden="true" className="group-aria-[expanded=false]/shelf:-rotate-90 rtl:group-aria-[expanded=false]/shelf:rotate-90 motion-safe:transition-transform motion-safe:duration-200" />
              </span>
            </button>
          ) : title}
        </h2>
        {!closed && action}
        {!collapsible && (
          <span className="shrink-0 text-end type-metadata whitespace-nowrap text-muted-foreground" role="status">{count}</span>
        )}
        {tools}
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
