import { notFound } from "next/navigation";
import ReaderPageClient from "./ReaderPageClient";

export default async function ReaderPage({
  params,
  searchParams,
}: {
  params: Promise<{ documentId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  // Keep page turns within the same reader instance.
  const { documentId } = await params;
  if (!/^[1-9]\d*$/.test(documentId) || !Number.isSafeInteger(Number(documentId))) notFound();
  const sp = await searchParams;

  return (
    <div data-document-reader className="relative h-full overflow-hidden bg-background">
      <ReaderPageClient key={`${documentId}/${sp.tgt ?? ""}`} documentId={documentId} />
    </div>
  );
}
