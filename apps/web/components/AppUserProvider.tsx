"use client";

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { timedFetch } from "@/lib/timedFetch";

// -------------------------
// Stores user info from API/me
// -- {id, clerkUserId, lastSeenAt}
// -------------------------
export type AppUser = {
  id: number;
  clerkUserId: string;
  lastSeenAt: string | null;
};

type AppUserState = {
  user: AppUser | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
};

const AppUserContext = createContext<AppUserState | null>(null);


export function AppUserProvider( { children }: { children: React.ReactNode }) {
  const { isSignedIn, userId } = useAuth();
  const attempt = useRef(0);

  const [user, setUser] = useState<AppUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // -------------------------
  // Refresh when the signed-in account changes
  // -------------------------
  const refresh = useCallback(async () => {
    const id = ++attempt.current;
    if (!isSignedIn) {
      setUser(null);
      setLoading(false);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      // Let the same-origin route mint the backend token from the session.
      const res = await timedFetch("/api/me", { cache: "no-store" }, 20000);
      if (!res.ok) {
        throw new Error("Account unavailable");
      }

      const data: AppUser = await res.json();
      if (!data?.id || data.clerkUserId !== userId) throw new Error("Invalid account");
      if (id === attempt.current) setUser(data);
    } catch {
      if (id !== attempt.current) return;
      setUser(null);
      setError("Account unavailable");
    } finally {
      if (id === attempt.current) setLoading(false);
    }
  }, [isSignedIn, userId]);

  // -------------------------
  // Load once when signed-in state changes
  // -------------------------
  useEffect(() => {
    refresh();
  }, [refresh]);

  // -------------------------
  // Only recreate user values if user | loading | error | refresh change
  // -------------------------
  const value = useMemo<AppUserState>(
    () => ({ user: user?.clerkUserId === userId ? user : null, loading, error, refresh }),
    [user, userId, loading, error, refresh]
  );

  return (
    <AppUserContext.Provider value={value}>
      {children}
    </AppUserContext.Provider>
  );
}


// -------------------------
// Returns AppUserContext value from nearest parent Provider
// -- useContext(): Must be called from child within <AppUserProvider>
// -------------------------
export function useAppUser() {
  const ctx = useContext(AppUserContext);
  if (!ctx) throw new Error("useAppUser must be used within <AppUserProvider>");
  return ctx;
}
