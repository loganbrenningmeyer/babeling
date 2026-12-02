"use client";

import * as React from "react";
import {
  Popover,
  PopoverTrigger,
  PopoverContent,
} from "@/components/ui/popover";
import { HelpCircle } from "lucide-react";

import { SourceNavInfo } from "./SourceNavInfo";
import { SourceClickInfo } from "./SourceClickInfo";
import { TargetClickInfo } from "./TargetClickInfo";
import { PageNavInfo } from "./PageNavInfo";
import { IPAClickInfo } from "./IPAClickInfo";
import { useMessages } from "@/app/hooks/useMessages";


export function HelpPopover() {
  // -------------------------
  // Use UI language messages
  // -------------------------
  const m = useMessages();
  const msgs = m.reader.helpPopover;

  const [open, setOpen] = React.useState(false);
  const closeTimeout = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  const openPopover = () => {
    if (closeTimeout.current) {
      clearTimeout(closeTimeout.current);
      closeTimeout.current = null;
    }
    setOpen(true);
  };

  // Give the pointer time to move from the trigger into the help panel.
  const closePopoverWithDelay = () => {
    closeTimeout.current = setTimeout(() => {
      setOpen(false);
    }, 150);
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <span
          onMouseEnter={openPopover}
          onMouseLeave={closePopoverWithDelay}
          className="inline-flex items-center text-muted-foreground hover:text-primary cursor-default"
          aria-label={msgs.helpLabel}
        >
          <HelpCircle className="h-4 w-4" />
        </span>
      </PopoverTrigger>

      <PopoverContent
        side="top"
        align="start"
        sideOffset={8}
        alignOffset={12}
        onMouseEnter={openPopover}
        onMouseLeave={closePopoverWithDelay}
        className="w-auto p-0 border shadow-lg"
      >
        <div className="border-b px-4 py-3 text-center">
          <div className="text-sm font-semibold">{msgs.header}</div>
        </div>

        <div className="flex flex-col gap-3 p-3">
          <PageNavInfo msgs={msgs.pageNav} />
          <SourceNavInfo msgs={msgs.sourceNav} />
          <SourceClickInfo msgs={msgs.sourceClick} />
          <TargetClickInfo msgs={msgs.targetClick} />
          <IPAClickInfo msgs={msgs.ipaClick} />
        </div>
      </PopoverContent>
    </Popover>
  );
}
