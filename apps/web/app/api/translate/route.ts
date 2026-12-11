import { getBackendToken } from "@/lib/server-api";
import { NextResponse } from "next/server";

export async function POST(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const { source_text, src_lang, tgt_lang } = await req.json();

  const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;

  const res = await fetch(`${API_BASE_URL}/translate`, {
    method: "POST",
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ source_text, src_lang, tgt_lang }),
  });

  if (!res.headers.get("content-type")?.includes("application/json")) {
    return NextResponse.json(
      { detail: "The translation service could not complete the request. Please retry." },
      { status: res.ok ? 502 : res.status },
    );
  }
  return new Response(res.body, {
    status: res.status,
    headers: { "Content-Type": "application/json" },
  });
}
