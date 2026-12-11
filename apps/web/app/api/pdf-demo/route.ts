import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { getApiBaseUrl } from "@/lib/server-api";

const ownerCookie = "babeling-pdf-demo-owner";

export async function POST(req: Request) {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const owner =
    (await cookies()).get(ownerCookie)?.value ?? crypto.randomUUID();
  const res = await fetch(new URL("/pdf-demo/documents", base.API_BASE_URL), {
    method: "POST",
    body: await req.formData(),
    headers: { "x-demo-owner": owner },
    signal: req.signal,
  });
  const response = new NextResponse(res.body, {
    status: res.status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "private, no-store",
    },
  });
  if (res.ok)
    response.cookies.set(ownerCookie, owner, {
      httpOnly: true,
      sameSite: "strict",
      secure: new URL(req.url).protocol === "https:",
      path: "/api/pdf-demo",
      maxAge: 31536000,
    });
  return response;
}

export async function GET(req: Request) {
  const base = getApiBaseUrl();
  if ("error" in base) return base.error;
  const owner = (await cookies()).get(ownerCookie)?.value;
  const params = new URL(req.url).searchParams;
  const key = params.get("document") ?? "";
  const page = Number(params.get("page"));
  if (
    !owner ||
    !/^[a-f0-9]{64}$/.test(key) ||
    !Number.isSafeInteger(page) ||
    page < 1
  )
    return NextResponse.json(
      { detail: "This saved page is unavailable." },
      { status: 404 }
    );
  const res = await fetch(
    new URL(`/pdf-demo/documents/${key}/pages/${page}`, base.API_BASE_URL),
    {
      headers: { "x-demo-owner": owner },
      cache: "no-store",
      signal: req.signal,
    }
  );
  return new Response(res.body, {
    status: res.status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "private, no-store",
    },
  });
}
