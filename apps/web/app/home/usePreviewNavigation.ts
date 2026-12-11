import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";

import { capturePreviewFrame, playPreviewFold } from "./previewFlap";

export const previewWheelMedia = "(any-hover: hover) and (any-pointer: fine)";
const reducedMotionMedia = "(prefers-reduced-motion: reduce)";

export function usePreviewNavigation(pageCount: number) {
  const [page, setPage] = useState(0);
  const pageIndex = useRef(0);
  const dots = useRef<HTMLDivElement>(null);
  const scrollTrack = useRef<HTMLDivElement>(null);
  const trackPosition = useRef(0);
  const gestureActive = useRef(false);
  const frame = useRef<HTMLDivElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const foldLayer = useRef<HTMLDivElement>(null);
  const cancelScrollAnimation = useRef<(() => void) | null>(null);
  const cancelButtonAnimation = useRef<(() => void) | null>(null);
  const buttonTurn = useRef<{
    index: number;
    snapshot: NonNullable<ReturnType<typeof capturePreviewFrame>>;
  } | null>(null);

  const clearScrollAnimation = useCallback(() => {
    cancelScrollAnimation.current?.();
    cancelScrollAnimation.current = null;
  }, []);

  const setDotPosition = useCallback((from: number, to = from, progress = 1) => {
    const rail = dots.current;
    if (!rail) return;
    const windowStart = (page: number) => Math.max(0, Math.min(pageCount - 3, page - 1));
    const start = windowStart(from);
    const offset = start + (windowStart(to) - start) * progress;
    const first = Math.round(offset);
    const position = from + (to - from) * progress;
    rail.style.setProperty("--dot-center", String(offset + 1));
    rail.style.setProperty("--preview-position", String(position));
    Array.from(rail.children).forEach((dot, index) => {
      dot.toggleAttribute("data-outside-window", index < first || index >= first + 3);
    });
    rail.setAttribute("data-window-ready", "");
  }, [pageCount]);

  const resetTrackPosition = useCallback(() => {
    const track = scrollTrack.current;
    if (!track || !window.matchMedia(previewWheelMedia).matches) return;

    const max = track.scrollHeight - track.clientHeight;
    // At the first and last examples, line up the track with the edge of the
    // pane so the homepage can scroll once there's nowhere left to turn.
    const position = pageIndex.current === 0 ? 0 : pageIndex.current === pageCount - 1 ? max : max / 2;

    track.scrollTop = position;
    trackPosition.current = track.scrollTop;
  }, [pageCount]);

  const selectPage = useCallback((next: number) => {
    const scroller = pane.current;
    if (scroller?.contains(document.activeElement)) {
      scroller.focus({ preventScroll: true });
    }
    pageIndex.current = next;
    setPage(next);
  }, []);

  const goTo = useCallback((next: number) => {
    const current = pageIndex.current;
    if (next < 0 || next >= pageCount || next === current) return;
    clearScrollAnimation();
    if (frame.current && pane.current && !window.matchMedia(reducedMotionMedia).matches) {
      const snapshot = capturePreviewFrame(frame.current, pane.current, current);
      if (snapshot) buttonTurn.current = { index: current, snapshot };
    }
    selectPage(next);
  }, [clearScrollAnimation, pageCount, selectPage]);

  useLayoutEffect(() => {
    const scroller = pane.current;
    const layer = foldLayer.current;
    const previewFrame = frame.current;
    const previous = buttonTurn.current;
    buttonTurn.current = null;
    clearScrollAnimation();
    setDotPosition(page);
    if (!scroller) return;
    scroller.scrollTop = 0;
    if (!gestureActive.current) resetTrackPosition();
    if (!previous || !layer || !previewFrame) return;
    const incoming = capturePreviewFrame(previewFrame, scroller, page);
    if (!incoming) return;
    const distance = page - previous.index;
    const stop = () => {
      cancel();
      cancelButtonAnimation.current = null;
    };
    const cancel = playPreviewFold(layer, previous.snapshot, incoming, distance > 0 ? 1 : -1,
      progress => setDotPosition(previous.index, page, progress), stop);
    cancelButtonAnimation.current = stop;
    return stop;
  }, [clearScrollAnimation, page, resetTrackPosition, setDotPosition]);

  useEffect(() => {
    const track = scrollTrack.current;
    const scroller = pane.current;
    const layer = foldLayer.current;
    const previewFrame = frame.current;
    if (!track || !scroller || !layer || !previewFrame) return;
    const wheelMedia = window.matchMedia(previewWheelMedia);
    const reducedMotion = window.matchMedia(reducedMotionMedia);
    const hasScrollEnd = "onscrollend" in track;
    let gestureTurned = false;
    let fallbackTimer: number | undefined;

    const endScroll = () => {
      if (!gestureActive.current) return;
      gestureActive.current = false;
      gestureTurned = false;
      if (!cancelScrollAnimation.current) resetTrackPosition();
    };

    const onScroll = () => {
      if (!wheelMedia.matches) return;
      const position = Math.max(0, Math.min(track.scrollTop, track.scrollHeight - track.clientHeight));
      const delta = position - trackPosition.current;
      trackPosition.current = position;
      if (!delta) return;

      gestureActive.current = true;
      if (!hasScrollEnd) {
        window.clearTimeout(fallbackTimer);
        // Older browsers lack a native gesture-end signal.
        fallbackTimer = window.setTimeout(endScroll, 220);
      }

      // Leave the track in place until native momentum ends, even if the
      // page is already visible by the time the gesture ends.
      if (gestureTurned || cancelScrollAnimation.current) {
        gestureTurned = true;
        return;
      }

      const direction = delta > 0 ? 1 : -1;
      const current = pageIndex.current;
      const destination = current + direction;
      if (destination < 0 || destination >= pageCount) return;
      gestureTurned = true;
      cancelButtonAnimation.current?.();
      if (!window.matchMedia(reducedMotionMedia).matches) {
        const outgoing = capturePreviewFrame(previewFrame, scroller, current);
        const incoming = capturePreviewFrame(previewFrame, scroller, destination, 0);
        if (outgoing && incoming) {
          cancelScrollAnimation.current = playPreviewFold(layer, outgoing, incoming, direction,
            progress => setDotPosition(current, destination, progress), () => selectPage(destination));
          return;
        }
      }
      selectPage(destination);
    };

    const syncTrack = () => {
      if (!gestureActive.current && !cancelScrollAnimation.current) resetTrackPosition();
    };
    const resetGesture = () => {
      gestureActive.current = false;
      gestureTurned = false;
      window.clearTimeout(fallbackTimer);
      clearScrollAnimation();
      cancelButtonAnimation.current?.();
      setDotPosition(pageIndex.current);
      resetTrackPosition();
    };
    const resize = new ResizeObserver(syncTrack);
    resize.observe(track);
    for (const slide of scroller.children) resize.observe(slide);
    track.addEventListener("scroll", onScroll, { passive: true });
    track.addEventListener("scrollend", endScroll);
    reducedMotion.addEventListener("change", resetGesture);
    wheelMedia.addEventListener("change", resetGesture);
    return () => {
      resize.disconnect();
      window.clearTimeout(fallbackTimer);
      track.removeEventListener("scroll", onScroll);
      track.removeEventListener("scrollend", endScroll);
      reducedMotion.removeEventListener("change", resetGesture);
      wheelMedia.removeEventListener("change", resetGesture);
      clearScrollAnimation();
    };
  }, [clearScrollAnimation, pageCount, resetTrackPosition, selectPage, setDotPosition]);

  return { page, goTo, frame, pane, foldLayer, scrollTrack, dots };
}
