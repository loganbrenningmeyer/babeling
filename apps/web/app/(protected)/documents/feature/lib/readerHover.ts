import type { AlignmentPayload } from "../types/pageTranslation";
import { readerUnit } from "./readerUnit";

// Pointer movement shouldn't schedule a render of ReaderPageClient. Each pane
// publishes just its current indices to the mounted paragraphs.
function pane() {
  let indices: number[] = [];
  const listeners = new Set<(indices: number[]) => void>();
  return {
    update(next: number[]) {
      indices = next;
      for (const listener of listeners) listener(next);
    },
    subscribe(listener: (indices: number[]) => void) {
      listeners.add(listener);
      listener(indices);
      return () => { listeners.delete(listener); };
    },
  };
}

export type HoverPane = Pick<ReturnType<typeof pane>, "subscribe">;

export type ReaderHover = ReturnType<typeof readerHover>;

export function readerHover(page: AlignmentPayload | undefined, swapped: boolean) {
  const source = pane();
  const target = pane();
  function hover(fromSource: boolean, index: number | null) {
    const links = fromSource !== swapped ? page?.align.srcToTgt : page?.align.tgtToSrc;
    const local = index === null ? [] : readerUnit(page, fromSource, swapped, index);
    const other = index === null ? [] : links?.[index] ?? [];
    source.update(fromSource ? local : other);
    target.update(fromSource ? other : local);
  }
  return {
    source, target,
    onSourceHover: (index: number | null) => hover(true, index),
    onTargetHover: (index: number | null) => hover(false, index),
  };
}
