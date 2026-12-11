import { getBackendToken } from "@/lib/server-api";
export async function POST(req: Request) {
  const auth = await getBackendToken();
  if ("error" in auth) return auth.error;
  const req_data = await req.json();

  const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;

  const res = await fetch(`${API_BASE_URL}/annotate`, {
    method: "POST",
    headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json", Accept: req.headers.get("accept") ?? "application/json" },
    body: JSON.stringify(req_data),
  });

  return new Response(res.body, {
    status: res.status,
    headers: {
      "Content-Type": res.headers.get("content-type") ?? "application/json",
      "Cache-Control": "no-store, no-transform",
      "X-Accel-Buffering": "no",
    },
  });
}
