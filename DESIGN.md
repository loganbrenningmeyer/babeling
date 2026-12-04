# Babeling design direction

Working document · 4 December 2026 · Based on Logan’s reader and library prototype reviews.

Babeling should feel crisp, clean, and minimal. Opening a book should feel like settling into a well-set bilingual edition. Classic typography gives the prose the professional, intellectual character Logan likes. Modern typography, precise alignment, and clear controls give the surrounding app its polish. Design the ordinary middle page first. It is the screen someone may spend an hour looking at.

## Decisions to carry forward

| Area | Direction | What a reader should experience |
| --- | --- | --- |
| Reading surface | Use the literary serif and comfortable measure of Paperback and Modern Classic. Keep the running title and chapter information modest. | On page 37, the eye goes straight to the next paragraph. Large titles and cover treatments belong where they introduce a book. |
| Bilingual layout | Use Parallel’s side-by-side spread on desktop. Align corresponding paragraph starts and give each language a stable place. Preserve swapping study direction and focusing either pane. | Look across to check a phrase, then return to the same line. Readers who use both languages frequently can keep both in view. |
| Contents | Start with the Margin Index rail tucked away. Opening Contents slides it out from the left and pushes the spread to the right. Closing it returns that space to the book. | The current page is identifiable in the index. Opening and closing the rail preserves the passage and reading position. |
| Interactive surfaces | Integrate common actions into the page. Favor a clear label, consistent placement, and a quiet resting state. Use borders and emphasis selectively. | A word reads as prose until the reader interacts with it. A page turn or lookup feels like part of reading. |
| Library and navigation | Carry the modern Index Room character most strongly here. Use aligned titles, authors, languages, and reading positions, with a clear route back into the current book. | Scan a collection quickly, recognize the last book, and resume it in one action. |

## What “less widget-like” means in use

On an untouched page of *Candide*, **carrosse** should have the same typographic weight as the surrounding sentence. On hover or tap, its English match becomes visible across the spread. A lookup opens near the passage, with pronunciation, meaning, and a way to save the word. Dismissing it leaves the reader’s eye where it started.

A borderless **Listen** control can sit quietly in the footer. Once listening is active, the next word tap does something different. Give that state a visible cue, such as a changed label and a restrained accent. Apply the same care to blur and reveal. Keep a generous touch target and visible keyboard focus even when the resting control has little visual weight. A fine edge on a floating definition can help distinguish it from the prose beneath it.

**Control study, 4 December 2026.** Logan prefers a volume icon for Listen and wants Blur adjustments to stay within the page. The current trial uses a speaker with an additional sound wave in listening mode. A short Blur label reveals its scope choices in the footer. Keep the speaker and its settings chevron together as one compact control. Opening it reveals scope and speed in the page flow so the passage stays visible. The wording for Blur and the presentation of the annotation card remain open.

**Component review, 4 December 2026.** Logan rejected the thin-line visual treatments for Listen and Blur. Their behavior remains useful, but both widgets need a new visual design. Review reusable components individually in the HTML design bible on branch `demo/catalog-shelf`, at `apps/web/public/catalog-demo/design-bible.html`. The annotation card is undecided.

## Reference and open choices

The current reference is the Margin Index reader on branch `demo/catalog-shelf`, at `apps/web/public/catalog-demo/classic.html?mix=register`. It combines the Parallel layout, Paperback typography, and Index Room navigation. The slide-out rail was added in commit `48d7e25`.

The exact serif, accent color, rule weight, and mobile treatment are still open. Cobalt is a promising cue for a selected page or active control. On phones, compare a side-by-side spread with an expanded study pane and readily accessible help. Use reading comfort and ease of returning to a line to decide the default.

## How to review the next iteration

1. Read several paragraphs with nothing selected. Check line length, contrast, and how easily the eye finds the next line in each language.
2. Ask a first-time reader to hear a word, save its meaning, and continue. Observe whether they find pronunciation and understand what tapping will do while Listen is active.
3. Open Contents, jump to the next passage, and close it. Check the push animation, keyboard focus, reduced-motion behavior, and resulting reading position on desktop and phone.
4. Return through the library. Check whether the book, language pair, and last reading position are recognizable at a glance.

When a review settles an open choice, update the relevant decision above and date the change with its rationale or prototype reference.
