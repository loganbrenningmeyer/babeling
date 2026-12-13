import { notFound } from "next/navigation";
import { getApiBaseUrl } from "@/lib/server-api";
import type { Book } from "@/app/(protected)/browse/Catalog";
import type { PublishedPage } from "@/app/read/[book]/GuestReader";
import { dictionaryRequest } from "@/app/(protected)/documents/feature/lib/dictionaryPage";
import Reader from "./Reader";

export const metadata = { title: "Dictionary first · Babeling" };
const lupin = "arsene-lupin-gentleman-cambrioleur";

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{
    book?: string;
    reading?: string;
    reference?: string;
    page?: string;
  }>;
}) {
  if (process.env.NODE_ENV !== "development") notFound();
  const base = getApiBaseUrl();
  if ("error" in base) throw new Error("Set the local API URL.");
  const query = await searchParams;
  const catalog = await fetch(base.API_BASE_URL + "/catalog", {
    next: { revalidate: 300 },
  });
  if (!catalog.ok) throw new Error("Catalog unavailable");
  const books: Book[] = await catalog.json();
  const book = books.find((b) => b.id === (query.book ?? lupin));
  if (!book) notFound();
  const reading = query.reading ?? "fr";
  const reference = query.reference ?? "en";
  const edition = book.editions[reading];
  if (!edition?.references.includes(reference)) notFound();
  const page = Number(
    query.page ?? (book.id === lupin && reading === "fr" ? 11 : 1)
  );
  if (!Number.isSafeInteger(page) || page < 1 || page > edition.totalPages)
    notFound();
  const pair = new URLSearchParams({ reading, reference });
  const res = await fetch(
    `${base.API_BASE_URL}/catalog/${book.id}/pages/${page}?${pair}`,
    { cache: "no-store" }
  );
  const alignment = res.ok
    ? ((await res.json()) as PublishedPage).alignment
    : null;
  const batch =
    alignment &&
    (await fetch(
      `${base.API_BASE_URL}/dictionary/reader-preview?lang=${reading}&reference=${reference}`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(dictionaryRequest(alignment, true)),
        cache: "no-store",
      }
    ));
  return (
    <Reader
      key={book.id + pair + page}
      books={books}
      book={book}
      reading={reading}
      reference={reference}
      page={page}
      alignment={alignment}
      entries={batch?.ok ? await batch.json() : null}
    />
  );
}
