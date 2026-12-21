import { getBackendToken } from "@/lib/server-api";
import { NextResponse } from "next/server";

export async function POST(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const { text, tgt_lang, arabic_source, include_word_timings } = await req.json();

  const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;

  const res = await fetch(`${API_BASE_URL}/pronounce`, {
    method: "POST",
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json" },
    body: JSON.stringify({
      text,
      tgt_lang,
      arabic_source: tgt_lang === "ar" ? arabic_source : undefined,
      include_word_timings: include_word_timings === true,
    }),
  });

  if (!res.ok) {
    const msg = await res.text().catch(() => "");
    const retryAfter = res.headers.get("Retry-After");
    return new NextResponse(msg || "Pronounce failed", {
      status: res.status,
      headers: res.status === 429 && retryAfter ? { "Retry-After": retryAfter } : undefined,
    });
  }

  return new NextResponse(res.body, {
    headers: {
      "Content-Type": res.headers.get("Content-Type") ?? "application/octet-stream",
      "Cache-Control": "no-store",
    },
  });
}
