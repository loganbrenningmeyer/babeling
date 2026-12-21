import { readingSequence } from "@/app/(protected)/documents/feature/lib/readingView";
import { notFound, redirect } from "next/navigation";
import { getApiBaseUrl } from "@/lib/server-api";
import { Recovery } from "@/components/Recovery";
import { loadCatalog } from "@/lib/catalog";
import { validateAlignment } from "@/app/(protected)/documents/feature/api/validateAlignment";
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
  if ("error" in base) return <Recovery reason="book" />;
  const { reading, reference } = query;
  if (!reading || !reference) {
    const books = await loadCatalog(true);
    if (!books) return <Recovery reason="catalog" />;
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
    { cache: "no-store", signal: AbortSignal.timeout(15000) }
  ).catch(() => null);
  if (!res) return <Recovery reason="book" />;
  if (res.status === 404) notFound();
  if (!res.ok) return <Recovery reason="book" />;
  let data: PublishedPage;
  let document;
  try {
    data = await res.json();
    document = decodeDocument(data.document);
    if (document.pages[0]?.pageNumber !== page || typeof data.reference !== "string") {
      return <Recovery reason="book" />;
    }
    if (data.alignment) validateAlignment(data.alignment);
  } catch {
    return <Recovery reason="book" />;
  }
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
