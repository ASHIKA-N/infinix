export const base = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
export async function api(
  path,
  body,
  method = body === undefined ? "GET" : "POST",
  signal,
) {
  let r;
  try {
    r = await fetch(base + "/api/" + path, {
      method,
      signal,
      credentials: "include",
      headers:
        body instanceof FormData
          ? { "X-Trayline": "1" }
          : { "Content-Type": "application/json", "X-Trayline": "1" },
      body: body instanceof FormData ? body : JSON.stringify(body),
    });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw Error("Connection lost. Check your network and try again.");
  }
  if (r.status === 204) return;
  const data = await r.json().catch(() => null);
  if (!r.ok || !data) {
    if (r.status === 401 && !path.startsWith("auth/"))
      window.dispatchEvent(new Event("expired"));
    throw Error(data?.detail || "Service unavailable. Try again shortly.");
  }
  return data;
}
export const money = (n) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(n);
export const date = (t) =>
  new Date(t).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
export const label = (s) =>
  s
    .toLowerCase()
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase());
export const brand = import.meta.env.VITE_APP_NAME || "Trayline";
export const go = (path) => {
  location.hash = "/" + path;
};
