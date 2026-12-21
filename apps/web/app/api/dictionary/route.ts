import { handleRoute } from "@/lib/route-errors";
import { NextRequest, NextResponse } from "next/server";
import { getApiBaseUrl } from "@/lib/server-api";

async function getHandler(request: NextRequest) {
  if (process.env.NODE_ENV !== "development")
    return new Response(null, { status: 404 });
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const params = new URLSearchParams(request.nextUrl.searchParams);
  const suffix = params.get("meta") === "1" ? "/sources" : "";
  params.delete("meta");
  try {
    const response = await fetch(
      `${base.API_BASE_URL}/dictionary${suffix}?${params}`,
      { cache: "no-store", signal: AbortSignal.timeout(30000) }
    );
    return NextResponse.json(await response.json(), {
      status: response.status,
    });
  } catch {
    return NextResponse.json(
      { detail: "Could not reach the local dictionary service." },
      { status: 503 }
    );
  }
}

export const GET = handleRoute(getHandler);
