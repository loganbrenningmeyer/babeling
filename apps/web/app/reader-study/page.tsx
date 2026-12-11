import type { Metadata } from "next";
import { ReaderComparison } from "./ReaderComparison";

export const metadata: Metadata = { title: "Reader study · Babeling" };

export default function ReaderStudyPage() {
  return <ReaderComparison />;
}
