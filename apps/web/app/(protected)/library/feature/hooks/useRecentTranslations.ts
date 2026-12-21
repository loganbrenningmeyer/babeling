"use client";

import useSWR from "swr";
import { useAppUser } from "@/components/AppUserProvider";
import { getRecentTranslations } from "../api/translations";

export function useRecentTranslations({ documentId }: { documentId: number }) {
  const { user, loading: accountLoading, error: accountError, refresh } = useAppUser();
  // The document card and Continue Reading share one list for this reader.
  // Scope cached reading positions to the current user and document.
  const { data, error, isLoading, mutate } = useSWR(
    user ? ["library-translations", user.id, documentId] : null,
    () => getRecentTranslations({ documentId }),
  );

  function removeTranslations(tgtLang?: string) {
    return mutate((current) => ({
      translations: tgtLang
        ? (current?.translations ?? []).filter((translation) => translation.tgtLang !== tgtLang)
        : [],
    }), { revalidate: false });
  }

  return {
    translations: data?.translations ?? [],
    loading: accountLoading || isLoading,
    error: accountError || error ? "unavailable" : null,
    retry: () => { if (!user) void refresh(); else void mutate().catch(() => {}); },
    removeTranslations,
  };
}
