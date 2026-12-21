import { handleRoute } from "@/lib/route-errors";
import { NextRequest, NextResponse } from "next/server";
import { getApiBaseUrl } from "@/lib/server-api";

async function getHandler(request: NextRequest) {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;

  try {
    const result = await fetch(
      `${base.API_BASE_URL}/gutenberg-catalog${request.nextUrl.search}`,
      { cache: "no-store", signal: AbortSignal.timeout(30000) },
    );
    const data = await result.json();
    if (!result.ok) {
      return NextResponse.json({ error: typeof data.detail === "string" ? data.detail : "Invalid catalog query" }, { status: result.status });
    }
    return NextResponse.json(data);
  } catch {
    return NextResponse.json({ error: "The local Gutenberg catalog is unavailable." }, { status: 503 });
  }
}

export const GET = handleRoute(getHandler);
