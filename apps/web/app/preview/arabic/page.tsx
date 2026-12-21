import { notFound } from "next/navigation";
import { ARABIC_BETA } from "@/types/langs";
import { ArabicReader } from "./ArabicReader";

export const metadata = { title: "Arabic reader · Babeling", robots: { index: false } };

export default function Page() {
  if (!ARABIC_BETA) notFound();
  return <ArabicReader />;
}
