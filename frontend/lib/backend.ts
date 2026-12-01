export function localBackendUrl(path: string) {
  const configuredOrigin = process.env.TRADING_BACKEND_URL ?? "http://127.0.0.1:8000";
  const origin = new URL(configuredOrigin.includes("://") ? configuredOrigin : `http://${configuredOrigin}`);
  const localHost = ["localhost", "127.0.0.1", "[::1]"].includes(origin.hostname);
  const renderPrivateHost = process.env.RENDER === "true" && origin.protocol === "http:" &&
    Boolean(origin.port) && Boolean(process.env.TRADING_BACKEND_TOKEN);
  if (!["http:", "https:"].includes(origin.protocol) || origin.username || origin.password ||
      (!localHost && origin.protocol !== "https:" && !renderPrivateHost)) {
    throw new Error("Remote backend URLs must use HTTPS, except for the authenticated Render private network.");
  }
  return new URL(path, origin);
}

export function backendHeaders(headers?: HeadersInit) {
  const result = new Headers(headers);
  const token = process.env.TRADING_BACKEND_TOKEN;
  if (token) result.set("X-Trading-Backend-Token", token);
  return result;
}
