import readingGrid from "@/app/components/ReadingGrid.module.css";
import { LibraryLanguagePreview } from "./LibraryLanguagePreview";

export const metadata = {
  title: "Library language pairs · Babeling",
  robots: { index: false },
};

export default function LibraryLanguagePairsPage() {
  return (
    <section className={readingGrid.pageGutter}>
      <div className={readingGrid.pageContent}>
        <header className={readingGrid.masthead}><h1 className="type-page-title">Library</h1></header>
        <LibraryLanguagePreview />
      </div>
    </section>
  );
}
