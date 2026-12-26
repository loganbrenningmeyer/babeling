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

## Implemented typography and page geometry

On `feature/ui-design-system`, the reader follows the Margin Index reference. These are the values to compare against when reviewing future layout changes.

| Element | Current treatment |
| --- | --- |
| Passage type | Paperback serif defaults to Iowan Old Style, then Palatino, Palatino Linotype, Georgia, and the device serif. Body passages use a 20px base size and 1.65 line height. Aa offers 15–28px type. Serif choices are Paperback serif, Georgia, and Spectral. Sans-serif choices are DM Sans, Source Sans 3, and Inter. |
| Interface type | General controls prefer Helvetica Neue, with Helvetica and Arial fallbacks. The app navigation wordmark uses weight 650 with −0.065em tracking. Navigation labels use 13px interface type. Contents and settings headings use sentence-case 11px semibold IBM Plex Mono with normal tracking. Tabs, chapter links and selectable options use sans-serif. Reader language labels use 11px semibold IBM Plex Mono, uppercase, with 0.055em tracking. |
| Paragraphs | Body paragraphs begin flush left in both panes, including the first line. A 20px vertical gap separates aligned rows. The space itself marks the paragraph break. |
| Column rules | Each desktop pane has a 1px foreground-colored horizontal rule directly above the passage, flush with its text edges. The center gutter is clear. The stacked phone layout uses one rule. |
| Spread width | Center the desktop spread within 1220px and inset the text by 3vw. The gutter is 4vw, bounded at 26–62px. At a 1320px viewport this yields roughly 90px outer margins and a 53px gutter. At widths up to 650px the outer inset is 12px. |

Desktop pane controls sit at the outer edges of the language header. Use a muted 18px outlined split-panel icon with a separate directional chevron with a 32px target and hover underline. Mirror the glyph for each side and reverse the chevron at the same edge to restore a pane. Label each action by role, such as “Hide reference text.” Phones use the reference-language disclosure.

### Moving through a book

- **Page header.** Align the three visible hamburger strokes with the left language label. Follow with the italic serif book title, a middle dot and a smaller sans-serif chapter. Put italic Aa immediately before the square-corner maximize control. Use blue glyphs and a short hover underline.
- **Language header.** Keep the language labels above their column rules while the passages scroll. The study label keeps its language color and the reference label uses muted ink. Use the shared blue for swap. As a desktop pane collapses, fade swap through its position change so it never crosses a moving label.
- **Contents.** Anchor the rail at the viewport edge. Its fixed-width contents and right border follow the same 300ms grid transition, including a reversal. Show the book information, chapter names and page ranges beneath the small Contents heading. Mark the current chapter and keep the list scrollable with the scrollbar hidden. The hamburger and Escape close the rail. Selecting a chapter closes it on phones.
- **Folio.** Align the footer rule to the reading width and center the current page and total, separated by a slash, between previous and next chevrons. Make the current page editable and jump on Enter or when focus leaves the field. Disable the chevron at each end. The reader footer contains only page navigation.
- **Phone spread.** Below 48rem, stack each study paragraph with its reference. Inset the reference paragraph and use slightly muted ink. Both passages use the selected reading typeface and size. The reference-language chevron collapses or restores reference passages. A single tap selects an alignment and a quick double-tap on the same study word opens its definition.
- **Illustrations.** Render each illustration once in the shared passage flow. Center it at its intrinsic size, constrain it to the available figure width (up to 80% of the reader container) and cap its height at 40dvh. Preserve its proportions and colors. Use square artwork edges and 28px gaps beside illustrations. Ordinary paragraph gaps are 20px.

### Keyboard shortcut help

The keyboard icon sits immediately before Aa in the reader header. Its accessible name and tooltip are **Keyboard shortcuts**. The compact square-corner popover uses the active page color and opens with the highlighted section headings **Page navigation** and **Blur controls**. Action labels sit on the left and keycaps on the right. The previous and next page tooltips also show their shortcuts. Escape closes the popover and restores focus to its trigger.

| Action | Existing keys |
| --- | --- |
| Previous or next page | Control or Command + Left or Right |
| Reveal the next reference sentence or reblur the last one | Right or Left with reference Blur on |
| Reveal the next reference paragraph or reblur the last one | Down or Up with reference Blur on |

The reveal shortcuts apply in the paired view and pause along with page shortcuts while an inline definition is open. Keep help limited to actions the reader supports.

## Word selection and inline definitions

| Element | Implemented behavior |
| --- | --- |
| Alignment | Hover paints the word and its matches in a square theme-blue tint. Join adjacent highlighted words across spaces where no punctuation intervenes. Surrounding punctuation stays clear. Keep apostrophes that belong to the word. Clicking a study word holds it and its matches in muted amber. Blue hover and reference blur previews remain available while the definition is open. |
| Placement | Open one inline note below the selected study paragraph. On phones, it appears before the reference paragraph. On desktop, it stays in the study column below the pair. A square-ended 2px line at 30% theme blue aligns with the passage edge and spans the note. Match its thickness with a subtle 2px bottom rule and 12px of padding above it. Inset the content 12px. Update the note for another selection and preserve the newly selected word’s screen position. |
| Pending lookup | Show the same clean headword from the first frame through the loaded entry. Leave out surrounding punctuation. Reserve one gloss line. After 250ms show localized “Looking up definition…” with cycling dots. Respect reduced motion with static dots. The word speaker appears after loading. |
| Dictionary entry | A 24px bold serif headword leads. Position the star beside it and the close × at the far edge. Show italic part of speech, a middle dot when both fields exist, IPA and word audio. Set the gloss in 18px medium type. A distinct base form follows 12px below in 12px muted regular type, e.g. “From rédiger”. |
| Save and close | The unsaved star has a muted outline. Hover shows an amber outline and hand cursor. The saved star has amber fill. Tooltip and accessible name identify Save to glossary or Remove from glossary. Keep the × muted with a short matching hover underline. Close or Escape dismisses the note. |
| Save confirmation | Use a square-corner notification. Set the confirmation text in the regular-weight UI sans-serif and the saved word in bold in the selected reader font. |
| Explanation and examples | One fine internal rule introduces the explanation and a spaced, muted bullet list. Give the list a localized accessible name. Hover or keyboard focus on a sentence opens its translation in an anchored bubble. Click or tap to pin and again to dismiss. The example stays stationary. |
| Audio | Give each example a separate speaker that becomes Stop during playback. Use PronunciationIcon for the headword, glossary pronunciation and each example. On activation, immediately replace the speaker with a stationary stop square and a rotating, open ring in the same muted foreground color. Keep that color and a transparent button background through hover, press, loading and playback. Press again to cancel a pending request or stop playback. Restore the speaker on completion, cancellation or failure. Keep the ring still for reduced motion. The shared reader player plays one selection at a time. Timestamped blue word highlights follow the headword or study-language example and clear on stop, completion or replacement. Keep passage playback in Listen. |

## Reader controls with expandable settings

Adopted 4 December 2026 for Listen beside the study language and Blur beside the reference language. Use the shared `ScopeControl` when a reading mode has both an on/off state and a retained scope. The HTML design bible on branch `demo/catalog-shelf` includes Listen and Blur specimens in `apps/web/public/catalog-demo/design-bible.html`.

| Element | Replication rule |
| --- | --- |
| Closed control | Reserve a 62 × 34px control with a rounded end on the toggle side and two square corners on the caret side. Place a fixed 28px circular toggle 3px inside its outer edge. On phones, mirror Blur with the toggle on the right beside the reference tag and the caret on the left. Muted fill means off and theme blue means on. Give the icon a localized action tooltip and expose its state with `aria-pressed`. |
| Disclosure | The adjacent chevron has a blue hover underline and rotates when expanded. Clicking it only opens or closes settings. The top tab keeps its closed pill width. Only the square-cornered settings panel beneath it grows to 144px for scope alone or 160px with a speed row over the page in 150ms. Keep the left edge fixed and expand to the right on desktop. On phones, put the language tags at the outer edges, with Listen to the right of the study tag and Blur to the left of the reference tag. The Blur panel opens inward, with its right edge flush with the control and its width capped by the reference header. Keep the toggle and passage stationary during every animation frame. Align the panel’s top edge with the closed tab’s bottom border. Keep the join continuous through the final closing frame. Honor reduced motion. |
| Settings | Use a short, left-aligned 11px semibold monospace heading with normal tracking. Put the passage instruction in the toggle tooltip. Stack full-row radio choices for Word, Sentence and Paragraph. Mark the checked label with semibold type and a 2px theme-blue underline offset by 4px. Retain scope while the mode is off. |
| Listen | Use muted/on speaker glyphs and the heading **Click to hear** (**Tap to hear** on touch). Add **Playback speed** after a full-width 1px rule with 12px of space above it. Make this rule slightly darker than the inset rules between scope choices. Arrange 0.5×, 0.75× and 1× in one row. Hover or focus underlines the chosen word, sentence or paragraph continuously across line wraps. Timed highlights in Listen and definition examples follow the same punctuation boundaries as hover. |
| Blur | Use the dotted opacity glyph for blurred text. Use Scan Text for visible text. Use the heading **Click to reveal** (**Tap to reveal** on touch). The circle toggles all reference blur. Its tooltip explains that selecting text reveals or hides it. Scope is the only settings group. Sentence preview underlines the aligned study sentence and visible reference words. Paragraph preview marks the paired paragraph margins. Spaces, punctuation and blank line ends in the reference text participate in preview and reveal for both scopes. Clicking toggles the chosen scope even while a definition is open. |
| Interaction check | Test toggling, scope selection while off, native radio arrow keys, visible keyboard focus, outside dismissal, and Escape returning focus to the chevron. Check both panel edges on a narrow phone. |

> Dropdown panels have square corners, a 1px neutral inner border, an opaque fill in the active page color, and no raised shadow.

Use the shared `dropdown-surface` class in `apps/web/app/globals.css` for Aa, Listen, Blur, select menus, action menus, and submenus. It uses `--background`, `--foreground`, and `--border` from the active palette. Reader settings use 12px padding on every side (6px in a constrained connected panel), measured to the heading highlight.

**Selection dropdowns.** Separate settings groups with one full-width, darker 1px rule. Separate adjacent option rows with lighter 1px rules inset 6px from each side. Give main dropdown headings a square-corner theme-blue tint hugging the text (16%). Give selected choices a full-row neutral ink tint (9%) and underline their text in theme blue. Keep font family subheadings plain, aligned with Font, with 12px above each group. Use the shared section, choices and row styles from `ScopeControl.module.css`. The italic **Aa** menu groups **Font size**, **Font**, and **Page style**. Use two font columns with one faint divider and stack the families when space is limited. Preview fonts in their reading typefaces. Show Auto, Light, Paper, and Dark in one row. Give Auto a diagonal light and dark swatch and a short divider to separate it from the manual choices. Preview the manual choices with Aa in their actual page and ink colors. Default to Auto, which matches the resolved app appearance, including the device appearance when the app theme is set to System. Apply the reader palette to the page, reader toolbar, contents panel, and top navigation while a document is open. Use the page background behind the top navigation and keep its horizontal divider. An explicit choice persists on the device independently of app appearance.

### Reusing the control

Import `ScopeControl` from `@/components/ScopeControl/ScopeControl`. Pass an ordered list of scope keys, their localized labels, the current scope and its change handler. Supply the mode icon, enabled state and toggle handler separately. Give the chevron its own accessible name. The parent owns the mode and scope, so changing a setting while off preserves that choice for the next activation. Use children for an optional secondary settings group, as Listen does for playback speed.

## Reference and open choices

The current reference is the Margin Index reader on branch `demo/catalog-shelf`, at `apps/web/public/catalog-demo/classic.html?mix=register`. It combines the Parallel layout, Paperback typography, and Index Room navigation. The slide-out rail was added in commit `48d7e25`.

The reader accent is index blue (#2148ac on light pages and #93b3ff on dark pages). Its current phone layout is the stacked paragraph pair described above. The catalogue and library prototypes remain references for future work.

## How to review the next iteration

1. Read several paragraphs with nothing selected. Check line length, contrast, and how easily the eye finds the next line in each language.
2. Ask a first-time reader to hear a word, save its meaning, and continue. Observe whether they find pronunciation and understand what tapping will do while Listen is active.
3. Open Contents, jump to the next passage, and close it. Check the push animation, keyboard focus, reduced-motion behavior, and resulting reading position on desktop and phone.
4. Return through the library. Check whether the book, language pair, and last reading position are recognizable at a glance.

When a review settles an open choice, update the relevant decision above and date the change with its rationale or prototype reference.
