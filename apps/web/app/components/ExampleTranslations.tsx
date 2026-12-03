"use client";

import ReactMarkdown from "react-markdown";
import { formatAnnotationExample } from "@/lib/annotationExample";
import { cn } from "@/lib/utils";
import { useMessages } from "@/app/hooks/useMessages";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

const exampleUnderline = "underline decoration-dotted decoration-1 decoration-muted-foreground/55 underline-offset-4 hover:decoration-foreground/75 focus-visible:decoration-foreground/75 aria-expanded:decoration-foreground/75";

export function ExampleTranslations({ examples, tapToTranslate }: {
  examples: { source: string; target: string }[];
  tapToTranslate: boolean;
}) {
  const m = useMessages();

  return (
    <TooltipProvider delayDuration={200}>
      <ul>
        {examples.map((ex, i) => (
          <li key={i}>
            {tapToTranslate ? (
              <Popover>
                <PopoverTrigger asChild>
                  <button type="button" className={cn("cursor-pointer text-start", exampleUnderline)}>
                    <ReactMarkdown components={{ p: "span" }}>{formatAnnotationExample(ex.target)}</ReactMarkdown>
                  </button>
                </PopoverTrigger>
                <PopoverContent aria-label={m.library.translation} collisionPadding={8} side="top"
                  className="w-fit max-w-[min(20rem,calc(100vw-1rem))] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto bg-foreground px-3 py-1.5 font-ui text-sm text-background">
                  <ReactMarkdown>{formatAnnotationExample(ex.source)}</ReactMarkdown>
                </PopoverContent>
              </Popover>
            ) : (
              <Tooltip>
                <TooltipTrigger asChild>
                  <span tabIndex={0} className={cn("cursor-help text-foreground", exampleUnderline)}>
                    <ReactMarkdown
                      components={{
                        p: ({ children }) => <span>{children}</span>,
                      }}
                    >
                      {formatAnnotationExample(ex.target)}
                    </ReactMarkdown>
                  </span>
                </TooltipTrigger>

                <TooltipContent className="text-sm font-ui text-background">
                  <ReactMarkdown
                    components={{
                      p: ({ children }) => <p className="m-0 text-background">{children}</p>,
                    }}
                  >
                    {formatAnnotationExample(ex.source)}
                  </ReactMarkdown>
                </TooltipContent>
              </Tooltip>
            )}
          </li>
        ))}
      </ul>
    </TooltipProvider>
  );
}
