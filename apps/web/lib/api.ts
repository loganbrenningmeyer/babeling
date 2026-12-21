import { timedFetch } from "./timedFetch";

export function apiUrl(path: string) {
  const base = process.env.NEXT_PUBLIC_API_URL;
  if (!base) throw new Error("NEXT_PUBLIC_API_URL is not set");
  // A phone on the LAN cannot reach the Mac's loopback API. Keep direct
  // uploads elsewhere so large books don't pass through the Next proxy.
  const loopback = ["localhost", "127.0.0.1", "[::1]"];
  if (typeof window !== "undefined" && loopback.includes(new URL(base).hostname)
      && !loopback.includes(window.location.hostname)) {
    return path === "/documents/browse" ? "/api/documents/upload" : `/api${path}`;
  }
  return `${base}${path}`;
}

// Next routes use the session cookie and mint their own backend token.
// Sending the backend JWT here overrides Clerk's normal session lookup.
export function apiFetch(path: string, token: string, init?: RequestInit) {
  const url = apiUrl(path);
  const headers = new Headers(init?.headers);
  if (!url.startsWith("/api/")) headers.set("Authorization", `Bearer ${token}`);
  return timedFetch(url, { ...init, headers }, path.includes("pdf") ? 90000 : 20000);
}
