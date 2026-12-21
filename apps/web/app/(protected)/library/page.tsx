"use client";

import { useMemo } from "react";
import { useMessages } from "@/app/hooks/useMessages";
import { LibraryPage } from "./feature/components/LibraryPage";
import { LibrarySkeleton } from "./feature/components/LibrarySkeleton";
import { useRecentDocuments } from "./feature/hooks/useRecentDocuments";
import { groupLibraryWorks } from "./feature/utils/works";
import { EmptyLibrary, LibraryScreen } from "./LibraryScreen";

export default function Library() {
  const m = useMessages();
  // The documents route already authenticates and resolves the app user.
  const { documents, removeDocument, loading, error, reload } = useRecentDocuments();
  const works = useMemo(() => groupLibraryWorks(documents), [documents]);

  return (
    <LibraryScreen>
      <title>{m.nav.library}</title>
      {error && (
        <div role="alert" className="grid justify-items-start gap-3 py-5">
          <p>{m.library.loadFailed}</p>
          <button className="min-h-11 rounded-xl bg-index-blue px-5 font-medium text-background" onClick={() => void reload()}>
            {m.reader.footer.retry}
          </button>
        </div>
      )}
      {works.length ? <LibraryPage works={works} onDeleted={removeDocument} />
        : loading ? <LibrarySkeleton /> : !error && <EmptyLibrary />}
    </LibraryScreen>
  );
}
