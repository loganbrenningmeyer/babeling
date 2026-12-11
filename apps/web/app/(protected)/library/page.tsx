"use client";

import { useMemo } from "react";
import { useAppUser } from "@/components/AppUserProvider";
import { useMessages } from "@/app/hooks/useMessages";
import { LibraryPage } from "./feature/components/LibraryPage";
import { LibrarySkeleton } from "./feature/components/LibrarySkeleton";
import { useRecentDocuments } from "./feature/hooks/useRecentDocuments";
import { groupLibraryWorks } from "./feature/utils/works";
import { EmptyLibrary, LibraryScreen } from "./LibraryScreen";

export default function Library() {
  const m = useMessages();
  const { loading: userLoading, error: userError } = useAppUser();
  const { documents, removeDocument, loading: docsLoading, error: docsError } = useRecentDocuments();
  const works = useMemo(() => groupLibraryWorks(documents), [documents]);

  return (
    <LibraryScreen>
      <title>{m.nav.library}</title>
      {userLoading || docsLoading ? <LibrarySkeleton /> : userError || docsError ? (
        <p role="alert">{m.library.error}: {userError ?? docsError}</p>
      ) : works.length ? <LibraryPage works={works} onDeleted={removeDocument} /> : <EmptyLibrary />}
    </LibraryScreen>
  );
}
