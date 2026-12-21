"use client";

import { HeaderActions } from "@/components/mobile/AccountSheet";

import { useBabelingApp } from "@/app/hooks/useBabelingApp";
import styles from "../Collections.module.css";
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
  const app = useBabelingApp();
  const [selection, setSelection] = useState<InputSelection | null>(null);
  const add = <AddTextPicker initial={selection ?? undefined} onConfirm={setSelection} />;
  return (
    <div className={`${styles.collection} ${readingGrid.pageGutter} min-h-screen ${selection && !app ? "pb-48" : "pb-8"}`}>
      <header className={`${styles.heading} ${readingGrid.masthead} ${readingGrid.pageContent}`}>
        <div>
          <h1 className="type-page-title-serif">{app ? m.nav.library : m.library.heading}</h1>
          {!app && <p className="mt-2 text-sm text-muted-foreground">{m.library.introduction}</p>}
        </div>
        <HeaderActions>{add}</HeaderActions>
      </header>
      {selection && <ReadingInput key={selection.type} selection={selection} onDismiss={app ? () => setSelection(null) : undefined} />}

      <div className={readingGrid.pageContent}>
        {children}
      </div>
    </div>
  );
}
