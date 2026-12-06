"use client";

import { Grid2X2, List } from "lucide-react";
import { useMessages } from "@/app/hooks/useMessages";

export function ReadingViewSwitch({ list, setList }: { list: boolean; setList: (list: boolean) => void }) {
  const { browse: copy } = useMessages();
  return (
    <div role="group" aria-label={copy.display} className="relative inline-flex border border-border-strong bg-background p-1">
      <span aria-hidden="true"
        className={`pointer-events-none absolute start-1 top-1 size-8 border border-border-strong bg-muted motion-safe:transition-transform motion-safe:duration-200 ${list ? "translate-x-full rtl:-translate-x-full" : ""}`} />
      {[
        { icon: Grid2X2, label: copy.covers, compact: false },
        { icon: List, label: copy.compactList, compact: true },
      ].map(({ icon: Icon, label, compact }) => (
        <button
          key={label}
          type="button"
          aria-label={label}
          title={label}
          aria-pressed={list === compact}
          className="relative grid size-8 cursor-pointer place-items-center rounded-none text-muted-foreground/80 transition-colors hover:text-foreground focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-index-blue aria-pressed:text-foreground"
          onClick={() => setList(compact)}
        >
          <Icon size={compact ? 18 : 16} strokeWidth={1.8} aria-hidden="true" />
        </button>
      ))}
    </div>
  );
}
