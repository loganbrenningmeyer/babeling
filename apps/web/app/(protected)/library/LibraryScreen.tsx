"use client";

import { EmptyCollection } from "@/app/components/EmptyCollection";
import { useState, type ReactNode } from "react";
import { AddTextPicker } from "../browse/AddTextPicker";
import { ReadingInput } from "../browse/ReadingInput";
import type { InputSelection } from "../browse/feature/components/TabbedInputCard";
import readingGrid from "@/app/components/ReadingGrid.module.css";

import { useMessages } from "@/app/hooks/useMessages";

export function EmptyLibrary() {
  const m = useMessages();
  return (
    <EmptyCollection message={m.library.empty} href="/browse" action={m.browse.browseCatalog} />
  );
}

export function LibraryScreen({ children }: { children: ReactNode }) {
  const m = useMessages();
  const [selection, setSelection] = useState<InputSelection | null>(null);
  return (
    <div className={`${readingGrid.pageGutter} min-h-screen ${selection ? "pb-48" : "pb-8"}`}>
      <header className={`${readingGrid.masthead} ${readingGrid.pageContent}`}>
        <div>
          <h1 className="type-page-title-serif">{m.library.heading}</h1>
          <p className="mt-2 text-sm text-muted-foreground">{m.library.introduction}</p>
        </div>
        <AddTextPicker initial={selection ?? undefined} onConfirm={setSelection} />
      </header>
      {selection && <ReadingInput key={selection.type} selection={selection} />}

      <div className={readingGrid.pageContent}>
        {children}
      </div>
    </div>
  );
}
