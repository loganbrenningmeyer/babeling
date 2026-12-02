"use client";

import useSWR from "swr";
import { useAppUser } from "@/components/AppUserProvider";
import { getRecentTranslations } from "../api/translations";

export function useRecentTranslations({ documentId }: { documentId: number }) {
  const { user } = useAppUser();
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
    loading: isLoading,
    error: error?.message ?? null,
    removeTranslations,
  };
}
