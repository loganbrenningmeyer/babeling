import { ReadingSetupPreview } from "@/app/preview/reading-setup/ReadingSetupPreview";

export const metadata = { title: "Reading setup · Babeling" };

export default async function ReadingSetupPage({ searchParams }: { searchParams: Promise<{ input?: string; book?: string }> }) {
  const { input, book } = await searchParams;
  return <ReadingSetupPreview onboarding initialInput={input === "paste" || input === "find" ? input : undefined} bookId={typeof book === "string" ? book : undefined} />;
}
