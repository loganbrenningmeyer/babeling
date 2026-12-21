// Keep the deadline active through response.json() and streamed preview reads.
// Older iPhone WebViews lack AbortSignal.any and AbortSignal.timeout.
export function deadline(ms: number, parent?: AbortSignal | null): AbortSignal {
  if (typeof AbortSignal.timeout === "function" && (!parent || typeof AbortSignal.any === "function")) {
    const timeout = AbortSignal.timeout(ms);
    return parent ? AbortSignal.any([parent, timeout]) : timeout;
  }
  if (parent?.aborted) return parent;
  const controller = new AbortController();
  const abort = () => controller.abort();
  const timer = setTimeout(() => controller.abort(new DOMException("Timeout", "TimeoutError")), ms);
  parent?.addEventListener("abort", abort, { once: true });
  controller.signal.addEventListener("abort", () => {
    clearTimeout(timer);
    parent?.removeEventListener("abort", abort);
  }, { once: true });
  return controller.signal;
}

export function timedFetch(url: string, init: RequestInit = {}, ms = 30000) {
  return fetch(url, { ...init, signal: deadline(ms, init.signal) });
}
