"use client";

import Image from "next/image";
import { useState } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import { coverFraming } from "@/lib/coverFraming";
import type { LibraryDocument } from "../types/document";

export function BookJacket({ document, size = "small" }: { document: LibraryDocument; size?: "small" | "large" | "grid" }) {
  const [failed, setFailed] = useState<string | null>(null);
  const src = document.coverImageSrc;
  const framing = document.catalogBookId ? coverFraming[document.catalogBookId] : undefined;
  const width = { small: "w-9 sm:w-10", large: "w-16 sm:w-[4.75rem]", grid: "w-full" }[size];
  return (
    <span aria-hidden="true" className={`relative flex aspect-[2/3] shrink-0 items-center justify-center bg-muted ${width}`}>
      {src && src !== failed
        ? <Image src={src} alt="" fill unoptimized onError={() => setFailed(src)} className="object-cover" style={framing} />
        : <span className="flex h-full w-full items-center justify-center border border-border-strong border-l-[3px] font-reading text-xl italic text-muted-foreground">
            {size === "grid"
              ? <span className="line-clamp-4 px-2 text-center [overflow-wrap:anywhere]">{document.title}</span>
              : Array.from(document.title.trim())[0] || "¶"}
          </span>}
    </span>
  );
}

export function Folio({ page, total }: { page?: number; total: number }) {
  const m = useMessages().library;
  return <span className="whitespace-nowrap font-folio text-xs tabular-nums">
    <span className="sr-only">{m.pageAbbrev} </span>{page ?? "—"}
    <span aria-hidden="true" className="text-muted-foreground"> / </span>
    <span className="sr-only"> {m.of} </span>{total}
  </span>;
}
