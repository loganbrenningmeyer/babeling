import { notFound } from "next/navigation";
import Explorer from "./Explorer";

export const metadata = { title: "Dictionary · Babeling" };

export default function DictionaryPage() {
  if (process.env.NODE_ENV !== "development") notFound();
  return <Explorer />;
}
