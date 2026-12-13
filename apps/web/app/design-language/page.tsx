import type { Metadata } from "next";
import { BrowseLanguageExample } from "./BrowseLanguageExample";
import { SharedPalette } from "./SharedPalette";
import { ReaderExample } from "./ReaderExample";

export const metadata: Metadata = { title: "Design language · Babeling" };

const entries = [
  ["Listen", "The speaker toggles passage playback mode. Open its chevron to choose Word, Sentence, or Paragraph and a playback speed. Hover previews the range that a click will play."],
  ["Blur", "The circle hides or reveals the reference passage. Its chevron sets the reveal unit independently. Click a blurred unit to reveal it and click again to hide it."],
  ["Selection menu", "Hover tints the row. The selected label keeps a 2px underline with a 4px offset. Closed triggers use a 1px hover underline. Keep flags clear and show keyboard focus."],
  ["Reading settings", "Aa opens the type-size slider, font families, and page styles. Change a setting to see it applied to the spread. The keyboard icon opens the shortcut list."],
  ["Aligned words", "Hover a study word to highlight its translation. Click to hold the pair in amber and open the inline note. On phones, tap to highlight a pair, then tap the highlighted study word again to open the note."],
  ["Inline definition", "The note follows the line containing the end of the sentence. The star saves the word and fills amber. Hover or focus an example for its translation, then click to pin it. Escape or × closes the note."],
  ["Pane controls", "Use the center arrows to swap languages. The outer controls focus one pane on desktop. On phones, the reference-language chevron collapses the stacked translation."],
  ["Page navigation", "Chevrons move one page at a time. The current page is an editable field. Enter commits a page number and Escape restores it. The first and last pages disable the corresponding arrow."],
  ["App navigation", "The toolbar above uses slash dividers and 13px labels. Hover underlines a destination. The active destination has a persistent current-color underline. The reading-language menu shows localized names and flags."],
] as const;

export default function DesignLanguagePage() {
  return <article className="mx-auto max-w-[70rem] px-4 pb-16 sm:px-10">
    <header className="border-b border-border py-8 sm:py-10">
      <h1 className="text-3xl font-semibold tracking-tight">Design language</h1>
      <p className="mt-2 text-muted-foreground">Color, typography and interaction patterns for the catalog and reader.</p>
      <nav className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm text-index-blue underline-offset-4">
        {Object.entries({ palette: "Colors", browse: "Catalog", typography: "Typography", reader: "Reader", interactions: "Interactions" }).map(([id, label]) =>
          <a key={id} href={`#${id}`} className="hover:underline">{label}</a>)}
      </nav>
    </header>
    <SharedPalette />
    <section className="border-b border-border py-6" aria-labelledby="browse">
      <h2 id="browse" className="text-lg font-semibold">Browse the catalog</h2>
      <p className="mt-2 max-w-[72ch] text-sm">The catalog groups editions by title, language or genre. A serif heading and a vertically centered book count introduce each shelf. Cover and list views share the same filters. Add your own text opens a separate dialog.</p>
      <BrowseLanguageExample />
      <p className="mt-2 max-w-[72ch] text-sm text-muted-foreground">Browse and Find a Book share this filter. A pale tint and colored underline mark each selected language. In the toolbar, the reader chooses one language under the Reading language heading.</p>
    </section>
    <section className="border-b border-border py-6" aria-labelledby="typography">
      <h2 id="typography" className="mb-4 text-lg font-semibold">Typography</h2>
      <dl className="grid items-baseline gap-x-5 gap-y-2 sm:grid-cols-[1fr_1.4fr]">
        <dt className="font-serif text-xl leading-[1.65]" lang="fr">Le vent souffle.</dt>
        <dd className="text-sm text-muted-foreground"><code>font-serif</code> · Passage text, shown at 20px with 1.65 line height. Uses Iowan Old Style, then Palatino, Palatino Linotype, Georgia, or the device serif.</dd>
        <dt className="font-sans text-sm">Reading settings</dt>
        <dd className="text-sm text-muted-foreground"><code>font-sans</code> · Interface text and controls. Uses Helvetica Neue, then Helvetica, Arial, or the device sans serif. <code>font-sans</code> uses the same stack.</dd>
        <dt className="font-sans text-sm">Browse / Library / Review</dt>
        <dd className="text-sm text-muted-foreground"><code>font-sans</code> · Navigation labels. Uses the same Helvetica Neue stack as <code>font-sans</code>.</dd>
        <dt className="font-mono text-[11px] font-semibold tracking-[.055em]">FRANÇAIS</dt>
        <dd className="text-sm text-muted-foreground"><code>font-mono</code> · IBM Plex Mono for language labels and settings headings, shown at 11px semibold. <code>font-mono</code> uses the same stack.</dd>
      </dl>
    </section>
    <section className="py-6" aria-labelledby="reader">
      <h2 id="reader" className="text-lg font-semibold">Reader components</h2>
      <p className="mb-4 mt-1 text-sm text-muted-foreground">Open either chevron to inspect its menu, or select <i lang="fr">vent</i> to inspect a definition. This two-page sample uses local text and glossary entries.</p>
      <ReaderExample />
    </section>
    <section aria-labelledby="interactions">
      <h2 id="interactions" className="mb-3 text-lg font-semibold">Interaction reference</h2>
      <dl>{entries.map(([term, description]) => <div key={term}
        className="grid gap-1 border-t border-border py-3 sm:grid-cols-[12rem_1fr] sm:gap-6">
        <dt className="font-medium">{term}</dt><dd className="max-w-[72ch] text-sm leading-relaxed">{description}</dd>
      </div>)}</dl>
    </section>
  </article>;
}
