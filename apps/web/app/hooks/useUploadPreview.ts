"use client";

import { useMessages } from "@/app/hooks/useMessages";
import { useEffect, useState } from "react";

type EpubPreview = Awaited<ReturnType<typeof import("@/lib/epubPreview").readEpubPreview>>;
const previews = new WeakMap<File, Promise<EpubPreview | undefined>>();

function uploadTitle(file: File, fallback: string) {
  return file.name.replace(/\.(?:epub|pdf|txt)$/i, "").trim() || fallback;
}

function epubPreview(file: File) {
  let result = previews.get(file);
  if (!result) {
    result = import("@/lib/epubPreview").then(module => module.readEpubPreview(file)).catch(() => undefined);
    previews.set(file, result);
  }
  return result;
}

export async function documentUploadTitle(file: File, fallback: string) {
  if (/\.epub$/i.test(file.name)) return (await epubPreview(file))?.title || uploadTitle(file, fallback);
  return uploadTitle(file, fallback);
}

export function useUploadPreview(file: File | null, showCover = false) {
  const fallback = useMessages().reader.toc.untitledDocument;
  const [preview, setPreview] = useState<{ file: File; title?: string; coverUrl?: string }>();
  useEffect(() => {
    if (!file || !/\.epub$/i.test(file.name)) return;
    let active = true;
    let url: string | undefined;
    void epubPreview(file).then(async result => {
      if (!active || !result) return;
      setPreview({ file, title: result.title });
      const cover = showCover && await result.cover;
      if (active && cover) {
        url = URL.createObjectURL(cover);
        setPreview({ file, title: result.title, coverUrl: url });
      }
    });
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [file, showCover]);
  const current = preview?.file === file ? preview : undefined;
  return { title: current?.title || (file ? uploadTitle(file, fallback) : undefined), coverUrl: current?.coverUrl };
}
