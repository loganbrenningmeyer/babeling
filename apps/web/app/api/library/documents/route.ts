import { handleRoute, upstream } from "@/lib/route-errors";
import { NextResponse } from "next/server";
import { getBackendToken, getApiBaseUrl } from "@/lib/server-api";

// -------------------------
// GET: /api/library/documents
// -- Gets user's documents and their info for the library page
// -------------------------
async function getHandler() {
  // -------------------------
  // Get Clerk token / API url
  // -------------------------
  const authResult = await getBackendToken();
  if ("error" in authResult) return authResult.error;

  const baseUrlResult = getApiBaseUrl();
  if ("error" in baseUrlResult) return baseUrlResult.error;

  const { token } = authResult;
  const { API_BASE_URL } = baseUrlResult;

  // -------------------------
  // Get user's documents
  // -------------------------
  const res = await upstream(`${API_BASE_URL}/library/documents?preview=true`, {
    method: "GET",
    headers: {
      Authorization: `Bearer ${token}`,
    },
    cache: "no-store",
  });

  const data: unknown = await res.json();

  // Normalize older bare-array responses to the envelope expected by the library.
  if (Array.isArray(data)) {
    return NextResponse.json({ documents: data }, { status: res.status });
  }

  if (
    data &&
    typeof data === "object" &&
    "documents" in data &&
    Array.isArray((data as { documents: unknown }).documents)
  ) {
    return NextResponse.json(data, { status: res.status });
  }

  return NextResponse.json({ error: "Invalid library response" }, { status: 502 });
}

export const GET = handleRoute(getHandler);
