"use client";

import { useEffect, useState } from "react";

export interface ApiResource<T> {
  data: T | null;
  loading: boolean;
  error: boolean;
}

/**
 * Fetch a typed API resource once on mount (or when `deps` change).
 *
 * Centralizes the loading/error/stale-setState cleanup that every dashboard
 * widget would otherwise re-implement. Keep widget-specific presentation in the
 * component; this owns only the fetch lifecycle.
 */
export function useApiResource<T>(
  fetcher: () => Promise<T>,
  deps: unknown[] = [],
): ApiResource<T> {
  const [state, setState] = useState<ApiResource<T>>({
    data: null,
    loading: true,
    error: false,
  });

  useEffect(() => {
    let active = true;
    setState({ data: null, loading: true, error: false });
    fetcher()
      .then((data) => {
        if (active) setState({ data, loading: false, error: false });
      })
      .catch(() => {
        if (active) setState({ data: null, loading: false, error: true });
      });
    return () => {
      active = false;
    };
    // `fetcher` is intentionally excluded; refetching is controlled via `deps`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return state;
}
