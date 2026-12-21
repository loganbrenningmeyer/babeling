"use client";

import { deadline } from "@/lib/timedFetch";
import { useMessages } from "@/app/hooks/useMessages";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";

type EpubPreview = Awaited<ReturnType<typeof import("@/lib/epubPreview").readEpubPreview>>;
const epubPreviews = new WeakMap<File, Promise<EpubPreview | undefined>>();

type PdfPreview = { language: string | null; sample: string; cover: string | null };
type GetToken = ReturnType<typeof useAuth>["getToken"];
const pdfPreviews = new WeakMap<File, { userId: string; result: Promise<PdfPreview | null> }>();

function uploadTitle(file: File, fallback: string) {
  return file.name.replace(/\.(?:epub|pdf|txt)$/i, "").trim() || fallback;
}

function epubPreview(file: File) {
  let result = epubPreviews.get(file);
  if (!result) {
    result = import("@/lib/epubPreview").then(module => module.readEpubPreview(file)).catch(() => undefined);
    epubPreviews.set(file, result);
  }
  return result;
}

export async function documentUploadTitle(file: File, fallback: string) {
  if (/\.epub$/i.test(file.name)) return (await epubPreview(file))?.title || uploadTitle(file, fallback);
  return uploadTitle(file, fallback);
}

async function readPdfPreview(file: File, getToken: GetToken, signal: AbortSignal): Promise<PdfPreview> {
  const token = await getToken({ template: "backend" });
  if (!token) throw new Error("PDF preview unavailable");
  const body = new FormData();
  body.set("file", file);
  const response = await apiFetch("/documents/pdf-preview", token, { method: "POST", body, signal });
  if (!response.ok) throw new Error("PDF preview unavailable");
  return response.json();
}

function pdfPreview(file: File, userId: string, getToken: GetToken) {
  const cached = pdfPreviews.get(file);
  if (cached?.userId === userId) return cached.result;

  // Share the upload when Select hands the file off to Start reading.
  const signal = deadline(30000);
  const result = Promise.race([
    readPdfPreview(file, getToken, signal),
    new Promise<never>((_, reject) => signal.addEventListener("abort", () => reject(), { once: true })),
  ]).catch(() => {
    if (pdfPreviews.get(file)?.result === result) pdfPreviews.delete(file);
    return null;
  });
  pdfPreviews.set(file, { userId, result });
  return result;
}

export function useUploadPreview(file: File | null, previewPdf = true) {
  const fallback = useMessages().reader.toc.untitledDocument;
  const { userId, getToken } = useAuth();
  const epubFile = file && /\.epub$/i.test(file.name) ? file : null;
  const pdfFile = previewPdf && file && /\.pdf$/i.test(file.name) ? file : null;
  const [epub, setEpub] = useState<{ file: File; data: EpubPreview | undefined; coverUrl?: string }>();
  const [pdf, setPdf] = useState<{ file: File; userId: string; data: PdfPreview | null }>();

  useEffect(() => {
    if (!epubFile) return;
    let active = true;
    let url: string | undefined;
    void epubPreview(epubFile).then(async result => {
      if (!active) return;
      setEpub({ file: epubFile, data: result });
      const cover = await result?.cover;
      if (active && cover) {
        url = URL.createObjectURL(cover);
        setEpub({ file: epubFile, data: result, coverUrl: url });
      }
    });
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [epubFile]);

  useEffect(() => {
    if (!pdfFile || !userId) return;
    let active = true;
    void pdfPreview(pdfFile, userId, getToken).then(data => {
      if (active) setPdf({ file: pdfFile, userId, data });
    });
    return () => { active = false; };
  }, [pdfFile, userId, getToken]);

  const currentEpub = epub?.file === epubFile ? epub : undefined;
  const currentPdf = pdf?.file === pdfFile && pdf.userId === userId ? pdf : undefined;
  return {
    epub: currentEpub?.data,
    preparingEpub: Boolean(epubFile && !currentEpub),
    title: currentEpub?.data?.title || (file ? uploadTitle(file, fallback) : undefined),
    coverUrl: currentEpub?.coverUrl ?? currentPdf?.data?.cover ?? undefined,
    pdf: currentPdf?.data,
    preparingPdf: Boolean(pdfFile && userId && !currentPdf),
  };
}
