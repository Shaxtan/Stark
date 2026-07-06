"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError, type User } from "@/lib/api-client";

/**
 * Client auth hook — loads the current user from /auth/me and exposes logout.
 * The session itself lives in the HttpOnly cookie; this just reflects identity.
 */
export function useAuth() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    api
      .me()
      .then((u) => {
        if (active) setUser(u);
      })
      .catch(async (err) => {
        if (!active) return;
        setUser(null);
        // Expired/invalid session: the cookie may still be present (middleware
        // only checks presence), so clear it server-side before redirecting —
        // otherwise the "authed → /" rule would bounce us into a loop.
        if (err instanceof ApiError && err.status === 401) {
          await api.logout().catch(() => {});
          router.replace("/login");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [router]);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setUser(null);
      router.replace("/login");
      router.refresh();
    }
  }, [router]);

  return { user, loading, logout };
}
