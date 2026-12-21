// Keep failures at the HTTP boundary. Never forward an upstream exception body.
const codes: Record<number, string> = {
  400: "invalid_request", 401: "sign_in_required", 403: "forbidden", 404: "not_found",
  409: "conflict", 413: "too_large", 415: "unsupported_format", 422: "invalid_input",
  429: "busy", 502: "invalid_response", 503: "unavailable", 504: "timeout",
};

function failure(status: number, source?: Headers) {
  const code = codes[status] ?? "request_failed";
  const requestId = source?.get("x-request-id") || crypto.randomUUID();
  const headers = new Headers({ "Cache-Control": "no-store", "X-Request-Id": requestId });
  const retry = source?.get("retry-after");
  if (retry) headers.set("Retry-After", retry);
  if (status >= 500) console.warn("Babeling request failed", { requestId, code, status });
  return Response.json({ code, error: "Request failed", requestId }, { status, headers });
}

class RequestFailure extends Error {
  constructor(readonly status: number, readonly headers?: Headers) { super(); }
}

export async function requestBody(req: Request) {
  const data = await req.json().catch(() => null);
  if (!data || typeof data !== "object" || Array.isArray(data)) throw new RequestFailure(400);
  return data;
}

export function handleRoute<Args extends unknown[]>(handler: (...args: Args) => Promise<Response>) {
  return async (...args: Args): Promise<Response> => {
    try {
      const result = await handler(...args);
      return result.status >= 400 ? failure(result.status, result.headers) : result;
    } catch (cause) {
      if (cause instanceof RequestFailure) return failure(cause.status, cause.headers);
      if (cause instanceof Error && cause.name === "AbortError") return failure(499);
      if (cause instanceof Error && cause.name === "TimeoutError") return failure(504);
      return failure(502);
    }
  };
}

export async function upstream(url: string | URL, init: RequestInit = {}) {
  const path = new URL(url).pathname;
  const slow = /\/(translate|annotate|align|page_translations|pronounce|pdf-demo|documents)(\/|$)/.test(path);
  const timeout = AbortSignal.timeout(slow ? 180000 : 20000);
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
  const response = await fetch(url, { ...init, signal }).catch(cause => {
    if (signal.aborted) throw signal.reason;
    if (cause instanceof TypeError) throw new RequestFailure(503);
    throw cause;
  });
  if (!response.ok) {
    void response.body?.cancel().catch(() => {});
    throw new RequestFailure(response.status, response.headers);
  }
  // Some routes stream audio, images or newline-delimited JSON. Do not buffer those.
  if (response.headers.get("content-type")?.toLowerCase().includes("text/html")) {
    void response.body?.cancel().catch(() => {});
    throw new RequestFailure(502);
  }
  return response;
}
