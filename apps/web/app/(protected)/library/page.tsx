"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { AddTextPicker } from "../browse/AddTextPicker";
import { ReadingInput } from "../browse/ReadingInput";
import type { InputSelection } from "../browse/feature/components/TabbedInputCard";
import readingGrid from "@/app/components/ReadingGrid.module.css";
import { Button } from "@/components/ui/button";
import { groupLibraryWorks } from "./feature/utils/works";
import { useAppUser } from "@/components/AppUserProvider";
import { useRecentDocuments } from "./feature/hooks/useRecentDocuments";

import { LibrarySkeleton } from "@/app/(protected)/library/feature/components/LibrarySkeleton";
import { LibraryPage } from "@/app/(protected)/library/feature/components/LibraryPage";
import { useMessages } from "@/app/hooks/useMessages";


export default function Library() {
  const m = useMessages();
  const [selection, setSelection] = useState<InputSelection | null>(null);

  // -------------------------
  // Load user information
  // -------------------------
  const { loading: userLoading, error: userError } = useAppUser();

  // -------------------------
  // Recent Documents / Glossary Items Hooks
  // -------------------------
  const {
    documents,
    loading: docsLoading,
    error: docsError,
  } = useRecentDocuments();

  const works = useMemo(() => groupLibraryWorks(documents), [documents]);

  return (
    <div className={`${readingGrid.pageGutter} min-h-screen ${selection ? "pb-48" : "pb-8"}`}>
      <header className={`${readingGrid.masthead} ${readingGrid.pageContent}`}>
        <h1>{m.nav.library}</h1>
        <AddTextPicker initial={selection ?? undefined} onConfirm={setSelection} />
      </header>
      {selection && <ReadingInput key={selection.type} selection={selection} />}

      <div className={readingGrid.pageContent}>
        {userLoading || docsLoading ? (
          <LibrarySkeleton />
        ) : userError || docsError ? (
          <p role="alert">{m.library.error}: {userError ?? docsError}</p>
        ) : (
          <div className="font-ui">
            {works.length === 0 ? (
              <div className="space-y-4 border-b border-border-strong pb-6">
                <p className="text-sm text-muted-foreground">{m.library.empty}</p>
                <Button asChild className="rounded-none">
                  <Link href="/browse">{m.browse.heading}</Link>
                </Button>
              </div>
            ) : (
              <LibraryPage works={works} />
            )}
          </div>
        )}
      </div>
    </div>
  );
}
