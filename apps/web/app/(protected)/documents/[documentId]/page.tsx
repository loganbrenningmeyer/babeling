import ReaderPageClient from "./ReaderPageClient";

export default async function ReaderPage({
  params,
  searchParams,
}: {
  params: Promise<{ documentId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  // Resolve route params on the server before handing the URL state to the reader.
  const { documentId } = await params;
  const sp = await searchParams;

  return (
    <div data-document-reader className="relative h-full overflow-hidden bg-background">
      <ReaderPageClient key={`${documentId}/${sp.tgt ?? ""}`} documentId={documentId} searchParams={sp} />
    </div>
  );
}
