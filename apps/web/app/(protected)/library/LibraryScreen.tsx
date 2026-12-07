"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { AddTextPicker } from "../browse/AddTextPicker";
import { ReadingInput } from "../browse/ReadingInput";
import type { InputSelection } from "../browse/feature/components/TabbedInputCard";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { Button } from "@/components/ui/button";

import { useMessages } from "@/app/hooks/useMessages";

export function EmptyLibrary() {
  const m = useMessages();
  return (
    <div className="space-y-4 border-b border-border-strong pb-6">
      <p className="text-sm text-muted-foreground">{m.library.empty}</p>
      <Button asChild className="rounded-none">
        <Link href="/browse">{m.browse.heading}</Link>
      </Button>
    </div>
  );
}

export function LibraryScreen({ children }: { children: ReactNode }) {
  const m = useMessages();
  const [selection, setSelection] = useState<InputSelection | null>(null);
  return (
    <div className={`${readingGrid.pageGutter} min-h-screen ${selection ? "pb-48" : "pb-8"}`}>
      <header className={`${readingGrid.masthead} ${readingGrid.pageContent}`}>
        <h1>{m.nav.library}</h1>
        <AddTextPicker initial={selection ?? undefined} onConfirm={setSelection} />
      </header>
      {selection && <ReadingInput key={selection.type} selection={selection} />}

      <div className={readingGrid.pageContent}>
        {children}
      </div>
    </div>
  );
}
