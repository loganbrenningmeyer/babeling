import { useEffect, useRef } from "react";

export const touchReader = "(width < 48rem), (pointer: coarse)";

// Delegate once per reader, including words in the positioned PDF sheets.
export function useStudyHold() {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = root.current;
    if (!element) return;
    const mobile = window.matchMedia(touchReader);
    let timer: number | undefined;
    let held = false;
    let start: Touch | undefined;

    function cancel() {
      window.clearTimeout(timer);
      start = undefined;
      held = false;
    }

    function begin(event: TouchEvent) {
      cancel();
      if (!mobile.matches || event.touches.length !== 1 || !(event.target instanceof Element)) return;
      const word = event.target.closest<HTMLElement>("[data-study-index]");
      if (!word) return;
      start = event.touches[0];
      timer = window.setTimeout(() => {
        if (!word.isConnected) return;
        held = true;
        // Use the same definition action as keyboard activation (click detail 0).
        word.click();
      }, 500);
    }

    function move(event: TouchEvent) {
      if (!start || held) return;
      const point = event.touches[0];
      if (event.touches.length !== 1 ||
          Math.hypot(point.clientX - start.clientX, point.clientY - start.clientY) > 10) cancel();
    }

    function finish(event: TouchEvent) {
      // Suppress the browser's follow-up tap only after a completed hold.
      if (held && event.cancelable) event.preventDefault();
      cancel();
    }

    element.addEventListener("touchstart", begin, { passive: true });
    element.addEventListener("touchmove", move, { passive: true });
    element.addEventListener("touchend", finish, { passive: false });
    element.addEventListener("touchcancel", cancel);
    mobile.addEventListener("change", cancel);
    return () => {
      cancel();
      element.removeEventListener("touchstart", begin);
      element.removeEventListener("touchmove", move);
      element.removeEventListener("touchend", finish);
      element.removeEventListener("touchcancel", cancel);
      mobile.removeEventListener("change", cancel);
    };
  }, []);
  return root;
}
