import { readingSequence } from "@/app/(protected)/documents/feature/lib/readingView";
import { notFound, redirect } from "next/navigation";
import { getApiBaseUrl } from "@/lib/server-api";
import type { Book } from "@/app/(protected)/browse/Catalog";
import {
  defaultReadingLanguage,
  resolveReferenceLanguage,
} from "@/app/(protected)/browse/readingLanguage";
import { GuestReader, type PublishedPage } from "./GuestReader";
import { decodeDocument } from "@/app/(protected)/documents/feature/api/documents";

export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ book: string }>;
  searchParams: Promise<{
    reading?: string;
    reference?: string;
    page?: string;
    resume?: string;
  }>;
}) {
  const [{ book }, query] = await Promise.all([params, searchParams]);
  const base = getApiBaseUrl();
  if ("error" in base) throw new Error("The reader API is not configured.");
  const { reading, reference } = query;
  if (!reading || !reference) {
    const res = await fetch(`${base.API_BASE_URL}/catalog`, {
      cache: "no-store",
    });
    if (!res.ok) throw new Error("Could not load catalog.");
    const books: Book[] = await res.json();
    const edition = books.find((item) => item.id === book);
    if (!edition) notFound();
    const language = defaultReadingLanguage(
      edition.editions,
      Object.keys(edition.editions),
      "en",
      null,
      edition.original
    );
    if (!language) notFound();
    const ref = resolveReferenceLanguage(
      edition.editions[language].references,
      null,
      "en"
    );
    redirect(
      `/read/${encodeURIComponent(book)}?${new URLSearchParams({ reading: language, reference: ref })}`
    );
  }
  const page = Number(query.page ?? 1);
  if (!Number.isSafeInteger(page) || page < 1) notFound();
  const pair = new URLSearchParams({ reading, reference });
  const res = await fetch(
    `${base.API_BASE_URL}/catalog/${encodeURIComponent(book)}/pages/${page}?${pair}`,
    { cache: "no-store" }
  );
  if (res.status === 404) notFound();
  if (!res.ok) throw new Error("Could not load the published page.");
  const data: PublishedPage = await res.json();
  const document = decodeDocument(data.document);
  const sequence = readingSequence(document.totalPages, document.readingView);
  const resolved = sequence.pages[sequence.indexOf(page)];
  if (resolved && resolved !== page) {
    if (query.resume) pair.set("resume", query.resume);
    redirect(`/read/${encodeURIComponent(book)}?${pair}&page=${resolved}`);
  }
  return (
    <GuestReader
      key={`${book}-${pair}`}
      book={book}
      reading={reading}
      reference={reference}
      page={page}
      document={document}
      translatedText={data.reference}
      alignment={data.alignment}
      resume={query.resume}
    />
  );
}
