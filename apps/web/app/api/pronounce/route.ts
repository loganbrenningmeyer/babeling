import { NextResponse } from "next/server";

export async function POST(req: Request) {
  const { text, tgt_lang, include_word_timings } = await req.json();

  const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;

  const res = await fetch(`${API_BASE_URL}/pronounce`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      text,
      tgt_lang,
      include_word_timings: include_word_timings === true,
    }),
  });

  if (!res.ok) {
    const msg = await res.text().catch(() => "");
    return new NextResponse(msg || "Pronounce failed", { status: res.status });
  }

  return new NextResponse(res.body, {
    headers: {
      "Content-Type": res.headers.get("Content-Type") ?? "application/octet-stream",
      "Cache-Control": "no-store",
    },
  });
}
