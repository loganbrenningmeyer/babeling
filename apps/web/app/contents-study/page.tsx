import type { Metadata } from "next";
import { ContentsStudy } from "./ContentsStudy";

export const metadata: Metadata = { title: "Contents study · Babeling" };

export default function ContentsStudyPage() {
  return <ContentsStudy />;
}
