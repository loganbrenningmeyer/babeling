import { notFound } from "next/navigation";
import { ARABIC_BETA } from "@/types/langs";
import { ArabicReader, type Cards } from "./ArabicReader";

export const metadata = { title: "Arabic reader · Babeling", robots: { index: false } };

async function loadCards(name: string): Promise<Cards | null> {
  if (process.env.NODE_ENV !== "development") return null;
  try {
    const result = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/arabic-demo/${name}`, {
      cache: "no-store", signal: AbortSignal.timeout(10000),
    });
    return result.ok ? await result.json() : null;
  } catch {
    return null;
  }
}

export default async function Page() {
  if (!ARABIC_BETA || process.env.NODE_ENV !== "development") notFound();
  const cards = await Promise.all(["garden", "market", "sample"].map(loadCards));
  return <ArabicReader cards={cards} />;
}
