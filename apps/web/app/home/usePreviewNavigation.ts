import { useCallback, useLayoutEffect, useRef, useState } from "react";

import { capturePreviewFrame, playPreviewFold } from "./previewFlap";

export const previewWheelMedia = "(any-hover: hover) and (any-pointer: fine)";
const reducedMotionMedia = "(prefers-reduced-motion: reduce)";

export function usePreviewNavigation(pageCount: number) {
  const [page, setPage] = useState(0);
  const frame = useRef<HTMLDivElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const foldLayer = useRef<HTMLDivElement>(null);
  const buttonTurn = useRef<{
    index: number;
    snapshot: NonNullable<ReturnType<typeof capturePreviewFrame>>;
  } | null>(null);

  const goTo = useCallback((next: number) => {
    if (next === page || next < 0 || next >= pageCount) return;
    if (frame.current && pane.current && !window.matchMedia(reducedMotionMedia).matches) {
      const snapshot = capturePreviewFrame(frame.current, pane.current, page);
      if (snapshot) buttonTurn.current = { index: page, snapshot };
    }
    if (pane.current?.contains(document.activeElement)) {
      pane.current.focus({ preventScroll: true });
    }
    setPage(next);
  }, [page, pageCount]);

  useLayoutEffect(() => {
    const scroller = pane.current;
    const layer = foldLayer.current;
    const previewFrame = frame.current;
    const previous = buttonTurn.current;
    buttonTurn.current = null;
    if (!scroller) return;
    scroller.scrollTop = 0;
    if (!previous || !layer || !previewFrame) return;
    const incoming = capturePreviewFrame(previewFrame, scroller, page);
    if (!incoming) return;
    const direction = page > previous.index ? 1 : -1;
    const snapshots = [previous.snapshot];
    for (let index = previous.index + direction; index !== page; index += direction) {
      const intermediate = capturePreviewFrame(previewFrame, scroller, index, 0);
      if (intermediate) snapshots.push(intermediate);
    }
    snapshots.push(incoming);
    const cancel = playPreviewFold(layer, snapshots, direction, () => cancel());
    return cancel;
  }, [page]);

  return { page, goTo, frame, pane, foldLayer };
}
