import { QueryClient, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
export const client = new QueryClient({
  defaultOptions: {
    queries: { retry: false, staleTime: 30000, refetchOnWindowFocus: false },
  },
});
export async function api<T = unknown>(
  path: string,
  method = "GET",
  data?: unknown,
): Promise<T> {
  const raw = typeof data === "string";
  const r = await fetch("/api/" + path, {
    method,
    headers: data
      ? { "Content-Type": raw ? "text/plain" : "application/json" }
      : undefined,
    body: raw ? data : JSON.stringify(data),
  });
  if (!r.ok) {
    if (r.status === 401 && path !== "auth/login" && path !== "auth/me")
      client.setQueryData(["auth/me"], null);
    const err = new Error(
      (await r.json().catch(() => null))?.detail || r.statusText,
    );
    if (path !== "auth/me") toast.error(err.message);
    throw err;
  }
  return r.json();
}
export function query<T>(path: string, interval?: number) {
  return useQuery({
    queryKey: [path],
    queryFn: () => api<T>(path),
    enabled: !!path,
    refetchInterval: interval || false,
  });
}
export const invalidate = (prefix = "") =>
  client.invalidateQueries({
    predicate: (q) => String(q.queryKey[0]).startsWith(prefix),
  });
export const scoped = (route: string, s: string) =>
  route +
  (route.includes("?") ? "&" : "?") +
  "site_id=" +
  encodeURIComponent(s);
export function download(name: string, blob: Blob) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
