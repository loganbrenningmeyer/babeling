import { loadCatalog } from "@/lib/catalog";
import { Recovery } from "@/components/Recovery";
import { AuthModalLauncher } from "@/app/components/AuthModalLauncher";
import { getServerMessages } from "@/app/i18n/serverMessages";
import { displayGutenbergAuthor } from "../(protected)/browse/feature/types/gutendex";
import { browseFacets } from "../(protected)/browse/catalogFacets";
import Catalog from "../(protected)/browse/Catalog";

export const dynamic = "force-dynamic";
export async function generateMetadata() {
  return { title: (await getServerMessages()).nav.browse };
}

export default async function Page({ searchParams }: { searchParams: Promise<{ input?: string; book?: string; auth?: string; redirect_to?: string }> }) {
  const { input, book: bookId, auth, redirect_to } = await searchParams;
  const initialInput = input === "paste" || input === "find" ? input : undefined;
  const books = await loadCatalog();
  if (!books) return <Recovery reason="catalog" />;
  const initialBookId = !initialInput && books.some(book => book.id === bookId) ? bookId : undefined;
  return <>
    {auth === "sign-up" && redirect_to && /^\/(?![/\\])/.test(redirect_to) &&
      <AuthModalLauncher forceRedirectUrl={redirect_to} />}
    <Catalog key={initialBookId ?? initialInput ?? "catalog"} initialInput={initialInput} initialBookId={initialBookId}
      books={books.map(book => ({
        ...book,
        ...browseFacets(book),
        authorSortName: book.author,
        author: displayGutenbergAuthor(book.author),
      }))} />
  </>;
}
