import { timedFetch } from "../../../../../lib/timedFetch";
import type { DictionaryPage } from "../components/Annotate/DictionaryCard";
import type { AlignmentPayload, TokenBlock } from "../types/pageTranslation";
import { studySelection } from "./readerUnit";

export function dictionaryRequest(page: AlignmentPayload, swapped: boolean) {
  const study = swapped ? page.src : page.tgt;
  const translation = swapped ? page.tgt : page.src;
  const groups: Record<number, string> = {};
  study.words.forEach((word, i) => {
    if (!/\p{L}/u.test(word)) return;
    const { ids, form } = studySelection(page, swapped, i);
    if (ids.length > 1 && form.length <= 512) groups[ids[0]] = form;
  });
  const pane = ({ words, spaces }: TokenBlock) => ({ words, spaces });
  return {
    study: pane(study),
    translation: pane(translation),
    links: swapped ? page.align.srcToTgt : page.align.tgtToSrc,
    groups,
  };
}

// The visible reader and its lookahead share the same alignment object.
// Keep pending requests as well as completed results until that page is evicted.
const pages = new WeakMap<AlignmentPayload, Map<string, Promise<DictionaryPage>>>();

export function loadDictionaryPage(
  page: AlignmentPayload, swapped: boolean, lang: string, reference: string,
  guestUrl?: string,
) {
  const key = JSON.stringify([swapped, lang, reference, guestUrl]);
  const cache = pages.get(page) ?? new Map<string, Promise<DictionaryPage>>();
  const cached = cache.get(key);
  if (cached) return cached;

  const query = new URLSearchParams({ lang, reference });
  // Guests name the published page; the server reads its words itself.
  const request = guestUrl
    ? timedFetch(`${guestUrl}&swapped=${swapped}`)
    : timedFetch(`/api/reader-dictionary?${query}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(dictionaryRequest(page, swapped)),
        cache: "no-store",
      });
  const task = request.then(response => {
    if (!response.ok) throw new Error("Dictionary unavailable");
    return response.json() as Promise<DictionaryPage>;
  }).then(data => {
    if (!data?.words || !data.groups) throw new Error("Invalid dictionary response");
    return data;
  });
  pages.set(page, cache);
  cache.set(key, task);
  // A failed speculative request must be retryable when the reader turns the page.
  void task.catch(() => cache.delete(key));
  return task;
}
