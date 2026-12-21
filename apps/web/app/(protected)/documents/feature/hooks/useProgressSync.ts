import { useCallback, useEffect, useRef, useState } from "react";
import { saveReadProgress } from "../api/readProgress";

// Serialize writes and coalesce skipped pages. A deliberate turn backwards wins too.
export function useProgressSync(user: string | null | undefined, documentId: number | undefined,
  tgtLang: string, currentPageNumber: number | undefined) {
  const [failedKey, setFailedKey] = useState<string>();
  const key = JSON.stringify([user, documentId, tgtLang]);
  const unsynced = key === failedKey;
  const queue = useRef(Promise.resolve());
  const latest = useRef(0);
  const save = useCallback(() => {
    if (!user) { latest.current++; return; }
    if (!documentId || !tgtLang || !currentPageNumber) return;
    const visit = ++latest.current;
    queue.current = queue.current.then(async () => {
      if (latest.current !== visit) return;
      try {
        await saveReadProgress({ documentId, tgtLang, currentPageNumber });
        if (latest.current === visit) setFailedKey(undefined);
      } catch {
        if (latest.current === visit) setFailedKey(key);
      }
    });
  }, [user, documentId, tgtLang, currentPageNumber, key]);

  useEffect(save, [save]);
  useEffect(() => {
    if (!unsynced) return;
    window.addEventListener("online", save);
    return () => window.removeEventListener("online", save);
  }, [unsynced, save]);
  return { unsynced, save };
}
