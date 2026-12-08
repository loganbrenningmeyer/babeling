"use client";

import { useLayoutEffect, useRef, useState, type ComponentProps } from "react";
import { ChevronDown } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { LanguageOptions } from "./LanguageOptions";
import style from "../../Catalog.module.css";

type Props = Omit<ComponentProps<typeof LanguageOptions>, "abbreviated" | "className"> & { summary?: string };

export function FittingLanguageOptions({ summary, ...props }: Props) {
  const filterRow = useRef<HTMLDivElement>(null);
  const fullNames = useRef<HTMLDivElement>(null);
  const [compactNames, setCompactNames] = useState(false);
  useLayoutEffect(() => {
    const row = filterRow.current;
    const full = fullNames.current;
    if (!row || !full) return;
    const measure = () => setCompactNames(full.offsetWidth > row.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(row);
    observer.observe(full);
    return () => observer.disconnect();
  }, []);

  const languageOptions = (abbreviated = false) => (
    <LanguageOptions {...props} abbreviated={abbreviated} className="flex w-fit max-w-full flex-wrap [&>*]:px-3" />
  );

  return (
    <>
      <div ref={filterRow} className={style.languageRow}>
        <span className="font-folio text-xs text-muted-foreground">{props.label}</span>
        <div ref={fullNames} className={style.fullLanguageNames} data-hidden={compactNames || undefined}>
          {languageOptions()}
        </div>
        {compactNames && languageOptions(true)}
      </div>
      <div className={style.languageDisclosure}>
        <Popover>
          <PopoverTrigger className="group cursor-pointer focus-visible:outline-2 focus-visible:outline-ring inline-flex min-h-10 max-w-full items-center gap-3 border-b border-border-strong text-sm">
            <span className="decoration-1 underline-offset-4 group-hover:underline">{props.label}</span>
            <span className="font-folio text-index-blue">{summary ?? props.selected.map(code => code.toUpperCase()).join(" + ")}</span>
            <ChevronDown aria-hidden="true" size={15} className="group-aria-expanded:rotate-180 motion-safe:transition-transform" />
          </PopoverTrigger>
          <PopoverContent align="start" className="w-fit max-w-[calc(100vw-2rem)] rounded-none border-0 p-0">
            {languageOptions()}
          </PopoverContent>
        </Popover>
      </div>
    </>
  );
}
