# Babeling design language

Updated 5 December 2026. This guide covers the catalog and bilingual reader. The [interactive reference](apps/web/app/design-language/page.tsx) includes the language filter and a working reader spread.

## Shared typography

Define text styles by their role in the interface. The Typography section of [globals.css](apps/web/app/globals.css) holds the shared families and reusable styles. The homepage hero uses `type-display` in Newsreader at optical size 72. Browse, Library and Vocabulary share the compact Newsreader page title.

Use the Inter-first `font-sans` family for general interface text, `font-serif` for Newsreader headings, and `font-mono` for IBM Plex Mono labels and standalone actions. The homepage uses `type-ui-lead` for introductory copy, `type-ui-instruction` for compact instructions, and `type-ui-action` for standalone actions.

| Role | Treatment |
| --- | --- |
| App page title | `type-page-title` uses Inter at 36px, weight 650, line height .98 and tracking −.071em. |
| Browse, Library and Vocabulary title | `type-page-title-serif` uses Newsreader at 36px, weight 650, line height .98 and tracking −.04em. |
| Shelf heading | `type-shelf-title` uses 24px Newsreader for book and vocabulary groups. |
| Book title and author | `type-book-title` uses italic Newsreader at 16px with a 20px line height. `type-book-author` uses Inter at 12px with a 16px line height. |
| Counts and metadata | `type-metadata` uses regular 11px IBM Plex Mono for shelf counts and Contents page numbers. `type-ui-label` uses semibold 11px mono for compact settings and help headings. |
| Reader passage | Share the default 20px size and 1.65 line height where appropriate. Let the Aa settings supply the passage family and selected size. |

## Browse

The localized masthead starts with **The catalog** and “Pick something a little beyond your comfort zone.” **Add your own text** opens a separate dialog for finding a book, uploading a file or pasting text. Keep the catalog visible when readers change filters or switch views.

| Element | Treatment |
| --- | --- |
| Masthead | Set the heading in 36px Newsreader with muted sans-serif copy below it. Let the secondary action wrap on small screens. Align headers and shelves within the same 1320px maximum width. |
| Reading language | Start the catalog filter with the account’s reading language when available. Readers can select several languages or clear the filter to see all editions. Browse and Find a Book share the bordered language options. Wide layouts show them inline. Compact layouts show a summary and chevron. |
| Filtering and arrangement | Use separate toggles for originals and, when signed in, books in the reader’s library. The arrangement menu offers title order, reading language and genre. The adjacent two-button control switches between covers and a compact list. |
| Shelf heading | Place a fine rule above the shelf. Use a 24px serif heading and a short vertical language-colored rule when the shelf represents one language. Align the small monospaced book count at the far edge, vertically centered with the heading even when it wraps. |
| Books | Keep title and author together. Use italic titles and smaller, muted author names. The cover grid scales from two columns on small phones to six on wide screens. In list view, align page counts and edition languages in dedicated columns. |
| Ready to read | After confirmation, the selection widget brings together the cover or input icon, title, author when available, and colored reading/reference language names. The icon-only arrow starts reading and becomes a spinner while the reader opens. Show opening errors beside the action. |

## Language identity and navigation

Use the shared language palette for names and edition codes. English is blue, French rose, Spanish amber, German violet and Italian emerald. Use the theme-aware text colors from [the language map](apps/web/types/langs.ts). Names are readable in the current interface language. In the reader, the study label carries the language color and the reference label uses muted ink.

The top navigation uses slash separators and a persistent current-color underline for the active destination. The signed-in reading-language button shows the localized name in IBM Plex Mono, its flag and a chevron. The menu heading is **Reading language**. An unset preference displays **Choose a language**. Each menu option names a language.

## Menu and focus states

| State | Visual cue |
| --- | --- |
| Closed trigger under the pointer | Underline its label by 1px. Icon-only dropdown triggers show a short 1px rule beneath the glyph. Keep the flag clear of the underline. |
| Pointer over an option | Tint the option background so the whole target is visible. The selected choice retains its own marking as the pointer moves. |
| Selected option | Underline the label by 2px with a 4px offset. Language names use their own text color. Radio rows use a quiet neutral fill, while Browse and Find a Book use the selected language’s pale tint. |
| Keyboard focus | Show a visible focus indicator. Pointer activation of close icons and ordinary controls suppresses the browser outline. The Find a Book search field keeps a focus treatment for text entry. |

Use the shared dropdown surface for settings. Match the active page background and ink, with square corners, a fine border and a flat surface. Set a small monospace legend across the top of the inner outlined group. Its pale blue band and blue leading edge distinguish the heading from selectable rows. Separate adjacent rows with fine inset rules. Use native radio or pressed states so selection is available to assistive technology.

## Reader typography and page geometry

| Element | Current treatment |
| --- | --- |
| Passage type | Paperback serif uses the shared Newsreader stack by default. Body passages use a 20px base size and 1.65 line height. Aa offers 15–28px type. Serif choices are Paperback serif, Georgia, and Spectral. Sans-serif choices are DM Sans, Source Sans 3, and Inter. |
| Interface type | General controls prefer Inter, with Helvetica Neue and Arial fallbacks. The app navigation wordmark uses weight 650 with −0.065em tracking. Navigation labels use 13px interface type. Contents and settings headings use sentence-case 11px semibold IBM Plex Mono with normal tracking. Tabs, chapter links and selectable options use sans-serif. Reader language labels use 11px semibold IBM Plex Mono, uppercase, with 0.055em tracking. |
| Paragraphs | Body paragraphs begin flush left in both panes, including the first line. A 20px vertical gap separates aligned rows. The space itself marks the paragraph break. |
| Column rules | Each desktop pane has a 1px foreground-colored horizontal rule directly above the passage, flush with its text edges. The center gutter is clear. The stacked phone layout uses one rule. |
| Spread width | Center the desktop spread within 1220px and inset the text by 3vw. The gutter is 4vw, bounded at 26–62px. At a 1320px viewport this yields roughly 90px outer margins and a 53px gutter. At widths up to 650px the outer inset is 12px. |

The Aa picker and Preferences preview the selectable reader fonts. Reflowable passages and the headword, base form and reading-language examples in word annotations follow the reader's selection. Annotation controls and explanatory copy use the interface families. Browse and Library book captions and Vocabulary entries use the shared Newsreader serif. Positioned PDFs use the shared serif or sans family according to the source text region.

Desktop pane controls sit at the outer edges of the language header. Use a muted 18px outlined split-panel icon with a separate directional chevron with a 32px target and hover underline. Mirror the glyph for each side and reverse the chevron at the same edge to restore a pane. Label each action by role, such as “Hide reference text.” Phones use the reference-language disclosure.

### Moving through a book

- **Page header.** Align the three visible hamburger strokes with the left language label. Follow with the italic serif book title, a middle dot and a smaller sans-serif chapter. Put italic Aa immediately before the square-corner maximize control. Use blue glyphs and a short hover underline.
- **Language header.** Keep the language labels above their column rules while the passages scroll. The study label keeps its language color and the reference label uses muted ink. Use the shared blue for swap. As a desktop pane collapses, fade swap through its position change so it never crosses a moving label.
- **Contents.** Anchor the rail at the viewport edge. Animate its right border and any movement of the spread together over 300ms, including a reversal. Show the book information, chapter names and page ranges beneath the small Contents heading. Mark the current chapter and keep the list scrollable with the scrollbar hidden. The hamburger and Escape close the rail. Selecting a chapter closes it on phones.
- **Folio.** Align the footer rule to the reading width and center the current page and total, separated by a slash, between previous and next chevrons. Make the current page editable and jump on Enter or when focus leaves the field. Disable the chevron at each end. The reader footer contains only page navigation.
- **Passage loading.** Use the same bottom-right status for page loading, translation and word alignment. Match the active page color with square corners, a fine border, a blue leading rule and 12px IBM Plex Mono. Reveal it after 250ms, keep it in place as the task changes and keep available text readable. During translation, center the three typing dots horizontally in the first row of the reading-language pane. Use a stationary ring and dots with reduced motion.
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
| Placement | Open one inline note in the study passage immediately after the rendered line containing the clicked word. Keep all words that already fit on that line above the note. Let the reader scroll past an open note freely. Recalculate the line when the passage reflows. A square-ended 2px line at 30% theme blue aligns with the passage edge and spans the note. Match its thickness with a subtle 2px bottom rule and 12px of padding above it. Inset the content 12px. Update the note for another selection and preserve the newly selected word’s screen position. |
| Pending lookup | Show the same clean headword from the first frame through the loaded entry. Leave out surrounding punctuation. Reserve one gloss line. After 250ms center three typing dots horizontally in the gloss area. Provide the localized lookup label to screen readers. Respect reduced motion with static dots. The word speaker appears after loading. |
| Dictionary entry | A 24px bold serif headword leads. Position the star beside it and the close × at the far edge. Show italic part of speech, a middle dot when both fields exist, IPA and word audio. Set the gloss in 18px medium type. A distinct base form follows 12px below in 12px muted regular type, e.g. “From rédiger”. |
| Save and close | The unsaved star has a muted outline. Hover shows an amber outline and hand cursor. The saved star has amber fill. Tooltip and accessible name identify Save to glossary or Remove from glossary. Keep the × muted with a short matching hover underline. Clicking the selected word again, pressing Escape, or using × dismisses the note. On phones, double-tap to open and single-tap the selected occurrence to close. |
| Save confirmation | Use a square-corner notification. Set the confirmation text in the regular-weight UI sans-serif and the saved word in bold in the selected reader font. |
| Explanation and examples | One fine internal rule introduces the explanation and a spaced, muted bullet list. Give the list a localized accessible name. Hover or keyboard focus on a sentence opens its translation in an anchored bubble. Click or tap to pin and again to dismiss. The example stays stationary. |
| Audio | Give each example a separate speaker that becomes Stop during playback. Use PronunciationIcon for the headword, glossary pronunciation and each example. On activation, immediately replace the speaker with a stationary stop square and a rotating, open ring in the same muted foreground color. Keep that color and a transparent button background through hover, press, loading and playback. Press again to cancel a pending request or stop playback. Restore the speaker on completion, cancellation or failure. Keep the ring still for reduced motion. The shared reader player plays one selection at a time. Timestamped blue word highlights follow the headword or study-language example and clear on stop, completion or replacement. Keep passage playback in Listen. |

## Reader controls with expandable settings

Use the shared `ScopeControl` when a reading mode has both an on/off state and a retained scope.

| Element | Replication rule |
| --- | --- |
| Closed control | Reserve a 62 × 34px control with a rounded end on the toggle side and two square corners on the caret side. Place a fixed 28px circular toggle 3px inside its outer edge. On phones, mirror Blur with the toggle on the right beside the reference tag and the caret on the left. Muted fill means off and theme blue means on. Give the icon a localized action tooltip and expose its state with `aria-pressed`. |
| Disclosure | The adjacent chevron has a 1px current-color hover underline and rotates when expanded. Clicking it only opens or closes settings. The top tab keeps its closed pill width. Only the square-cornered settings panel beneath it grows to 144px for scope alone or 160px with a speed row over the page in 150ms. Keep the left edge fixed and expand to the right on desktop. On phones, put the language tags at the outer edges, with Listen to the right of the study tag and Blur to the left of the reference tag. The Blur panel opens inward, with its right edge flush with the control and its width capped by the reference header. Keep the toggle and passage stationary during every animation frame. Align the panel’s top edge with the closed tab’s bottom border. Keep the join continuous through the final closing frame. Honor reduced motion. |
| Settings | Use a short, left-aligned 11px semibold monospace heading with normal tracking. Put the passage instruction in the toggle tooltip. Stack full-row radio choices for Word, Sentence and Paragraph. Mark the checked label with semibold type and a 2px foreground underline offset by 4px. Retain scope while the mode is off. |
| Listen | Use muted/on speaker glyphs and the heading **Click to hear** (**Tap to hear** on touch). Add **Playback speed** after a full-width 1px rule with 12px of space above it. Make this rule slightly darker than the inset rules between scope choices. Arrange 0.5×, 0.75× and 1× in one row. Hover or focus underlines the chosen word, sentence or paragraph continuously across line wraps. Timed highlights in Listen and definition examples follow the same punctuation boundaries as hover. |
| Blur | Use the dotted opacity glyph for blurred text. Use Scan Text for visible text. Use the heading **Click to toggle** (**Tap to toggle** on touch). The circle toggles all reference blur. Its tooltip explains that selecting text reveals or hides it. Scope is the only settings group. Sentence preview underlines the aligned study sentence and visible reference words. Paragraph preview marks the paired paragraph margins. Spaces, punctuation and blank line ends in the reference text participate in preview and reveal for both scopes. Clicking toggles the chosen scope even while a definition is open. |
| Interaction check | Test toggling, scope selection while off, native radio arrow keys, visible keyboard focus, outside dismissal, and Escape returning focus to the chevron. Check both panel edges on a narrow phone. |

### Reading settings

The italic **Aa** menu groups **Font size**, **Font**, and **Page style**. Use two font columns with one faint divider and stack the families when space is limited. Preview fonts in their reading typefaces. Show Auto, Light, Paper, and Dark in one row. Give Auto a diagonal light and dark swatch and a short divider to separate it from the manual choices. Preview the manual choices with Aa in their actual page and ink colors. Default to Auto, which matches the resolved app appearance, including the device appearance when the app theme is set to System. Apply the reader palette to the page, reader toolbar, and contents panel. The top navigation and its menus use the app theme. An explicit page style persists on the device until the reader chooses Auto or changes the app theme.

### Reusing the control

Import `ScopeControl` from `@/components/ScopeControl/ScopeControl`. Pass an ordered list of scope keys, their localized labels, the current scope and its change handler. Supply the mode icon, enabled state and toggle handler separately. Give the chevron its own accessible name. The parent owns the mode and scope, so changing a setting while off preserves that choice for the next activation. Use children for an optional secondary settings group, as Listen does for playback speed.

## Review in context

- Switch between covers and list view, narrow the viewport, and check shelf counts against wrapped headings. Change the catalog filter and confirm that the account’s reading language stays recognizable in the toolbar.
- Compare the same interaction in Reading language, Arrange, Aa, Listen and Blur. Hover an unselected option, navigate by keyboard, select a choice, then dismiss the menu. Check label color, underline, focus and flags.
- Read an aligned paragraph on desktop and phone. Open Contents, jump to a chapter, look up a word, play its pronunciation and resume reading. Check alignment and reading position after each layout change.
