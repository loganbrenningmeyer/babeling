"use client";

import { Fragment } from "react";
import { Keyboard } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useMessages } from "@/app/hooks/useMessages";
import scopeStyles from "@/components/ScopeControl/ScopeControl.module.css";
import type { ReaderPageStyle } from "../../hooks/useReaderPageStyle";
import layout from "../Reader/ReaderLayout.module.css";

function ShortcutRows({ rows }: { rows: { action: string; keys: string[] }[] }) {
  return (
    <dl className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 p-1.5">
      {rows.map(({ action, keys }) => (
        <Fragment key={action}>
          <dt>{action}</dt>
          <dd className="flex items-center justify-end gap-1 whitespace-nowrap">
            {keys.map(key => key === "+" ? (
              <span key={key} className="text-muted-foreground">{key}</span>
            ) : (
              <kbd key={key} className="min-w-5 border border-border px-1 text-center font-folio text-xs leading-5">{key}</kbd>
            ))}
          </dd>
        </Fragment>
      ))}
    </dl>
  );
}

export function HelpPopover({ pageStyle, inert }: { pageStyle?: ReaderPageStyle; inert: boolean }) {
  const { shortcutsLabel, shortcutsBlur, pageNav, sourceNav } = useMessages().reader.helpPopover;

  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" inert={inert} aria-label={shortcutsLabel} title={shortcutsLabel}
          className={`${layout.underlineControl} relative grid size-8 shrink-0 cursor-pointer place-items-center text-index-blue`}>
          <Keyboard aria-hidden="true" className="size-4" />
        </button>
      </PopoverTrigger>
      <PopoverContent data-reader-shortcuts="" data-page-style={pageStyle} align="end"
        collisionPadding={8} aria-label={shortcutsLabel}
        className="dropdown-surface w-[19rem] max-h-[var(--radix-popover-content-available-height)] max-w-[calc(100vw-1rem)] overflow-y-auto rounded-none border-0 bg-background p-1.5 font-ui text-sm text-foreground shadow-none ring-1 ring-inset ring-border focus-visible:outline-2 focus-visible:outline-ring motion-reduce:animate-none">
        <section className={scopeStyles.settingsGroup}>
          <h2 className={`${scopeStyles.headingTint} font-folio text-[11px] font-semibold`}>{pageNav.header}</h2>
          <ShortcutRows rows={[
            { action: pageNav.prevPage, keys: ["Ctrl / ⌘", "+", "←"] },
            { action: pageNav.nextPage, keys: ["Ctrl / ⌘", "+", "→"] },
          ]} />
        </section>
        <section className={scopeStyles.settingsGroup}>
          <h2 className={`${scopeStyles.headingTint} font-folio text-[11px] font-semibold`}>{shortcutsBlur}</h2>
          <ShortcutRows rows={[
            { action: sourceNav.revealSent, keys: ["→"] },
            { action: sourceNav.hideSent, keys: ["←"] },
            { action: sourceNav.revealPar, keys: ["↓"] },
            { action: sourceNav.hidePar, keys: ["↑"] },
          ]} />
        </section>
      </PopoverContent>
    </Popover>
  );
}
