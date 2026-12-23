import { useCallback, useEffect, useRef, useState } from "react";

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new ApiError(0, "The server is not reachable");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && path !== "/session") window.dispatchEvent(new Event("signed-out"));
    throw new ApiError(response.status, typeof body?.detail === "string" ? body.detail : "Something went wrong");
  }
  return body as T;
}

export const get = <T,>(path: string) => request<T>(path);
export const post = <T = unknown,>(path: string, body: unknown = {}) =>
  request<T>(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

/** One open line to the server. The number changes whenever anything in the shop changes. */
export function useChanges(on: boolean) {
  const [change, setChange] = useState(0);
  const [connected, setConnected] = useState(true);
  useEffect(() => {
    if (!on) return;
    const line = new EventSource("/api/changes");
    line.onopen = () => setConnected(true);
    line.onmessage = (e) => setChange(Number(e.data) + 1);
    line.onerror = () => setConnected(false);
    return () => line.close();
  }, [on]);
  return { change, connected };
}

/** Loads data, and loads it again when `change` moves. Never shows an older answer over a newer one. */
export function useData<T>(path: string | null, change: number) {
  const [data, setData] = useState<{ path: string; value: T } | null>(null);
  const [error, setError] = useState("");
  const latest = useRef(0);
  const load = useCallback(async () => {
    if (!path) return;
    const mine = ++latest.current;
    try {
      const value = await get<T>(path);
      if (mine === latest.current) {
        setData({ path, value });
        setError("");
      }
    } catch (e) {
      if (mine === latest.current) setError((e as Error).message);
    }
  }, [path]);
  useEffect(() => void load(), [load, change]);
  return { data: data && data.path === path ? data.value : null, error, reload: load };
}
