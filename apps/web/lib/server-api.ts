import { NextResponse } from "next/server";
import { auth } from "@clerk/nextjs/server";

type ThemePref = "system" | "light" | "dark";

// -------------------------
// Get Clerk token
// -------------------------
export async function getBackendToken() {
  const { userId, getToken } = await auth();
  if (!userId) {
    return { error: NextResponse.json({ error: "Unauthorized" }, { status: 401 }) };
  }

  let token: string | null = null;
  try {
    // FastAPI verifies the backend token template using Clerk's signing keys.
    token = await getToken({ template: "backend" });
  } catch {
    return { error: NextResponse.json({ error: "Unauthorized" }, { status: 401 }) };
  }

  if (!token) {
    return {
      error: NextResponse.json(
        { error: "Missing backend token" },
        { status: 401 }
      ),
    };
  }

  return { token };
}

// -------------------------
// Get backend API url
// -------------------------
export function getApiBaseUrl() {
  const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;
  if (!API_BASE_URL) {
    return {
      error: NextResponse.json(
        { error: "NEXT_PUBLIC_API_URL is not set" },
        { status: 500 }
      ),
    };
  }
  return { API_BASE_URL };
}

// -------------------------
// Get saved theme for initial SSR
// -------------------------
export async function getInitialPreferences(): Promise<{ theme: ThemePref; uiLang?: string } | null> {
  const { userId, getToken } = await auth();
  if (!userId) {
    return null;
  }

  let token: string | null = null;
  try {
    token = await getToken({ template: "backend" });
  } catch {
    return null;
  }

  if (!token) {
    return null;
  }

  const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;
  if (!API_BASE_URL) {
    return null;
  }

  try {
    const res = await fetch(`${API_BASE_URL}/user_preferences`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
      },
      cache: "no-store",
    });

    if (!res.ok) {
      return null;
    }

    const data = (await res.json()) as { theme?: unknown; preferred_ui_lang?: string };
    if (
      data.theme === "system" ||
      data.theme === "light" ||
      data.theme === "dark"
    ) {
      return { theme: data.theme, uiLang: data.preferred_ui_lang };
    }
  } catch {
    return null;
  }

  return null;
}
