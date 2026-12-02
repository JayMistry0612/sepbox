import {
  AdminInfo,
  AdminOverview,
  ChaosConfigUpdate,
  ChaosSnapshot,
  HealthResponse,
  ProbeResult,
  TrafficLogResponse,
  WebhookDelivery,
  WebhookSubscription,
} from "../types";
import {
  clearSandboxTraffic,
  createSandboxWebhook,
  deleteSandboxWebhook,
  getSandboxAdminInfo,
  getSandboxChaos,
  getSandboxDeliveries,
  getSandboxHealth,
  getSandboxOverview,
  getSandboxTraffic,
  getSandboxWebhooks,
  replaySandboxDelivery,
  resetSandboxChaos,
  simulateSandboxProbe,
  updateSandboxChaos,
} from "./sandbox";

export type EngineMode = "connecting" | "live" | "sandbox";

const DEFAULT_TIMEOUT_MS = 1500;

let currentMode: EngineMode = "connecting";
let initialProbePromise: Promise<EngineMode> | null = null;
const modeListeners = new Set<(mode: EngineMode) => void>();

function setEngineMode(mode: EngineMode) {
  if (currentMode === mode) return;
  currentMode = mode;
  for (const listener of modeListeners) {
    listener(mode);
  }
}

export function getEngineMode(): EngineMode {
  return currentMode;
}

export function subscribeEngineMode(
  listener: (mode: EngineMode) => void
): () => void {
  modeListeners.add(listener);
  return () => {
    modeListeners.delete(listener);
  };
}

export function getEngineUrl(): string {
  const url = process.env.NEXT_PUBLIC_ENGINE_URL;
  if (!url || url.trim() === "") {
    return "http://localhost:8000";
  }
  return url.replace(/\/+$/, "");
}

async function fetchWithTimeout(
  url: string,
  options: RequestInit = {},
  timeoutMs = DEFAULT_TIMEOUT_MS
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, {
      ...options,
      signal: controller.signal,
      cache: "no-store",
    });
  } finally {
    clearTimeout(timer);
  }
}

function isNetworkFailure(err: unknown): boolean {
  if (err instanceof TypeError) return true;
  if (err instanceof DOMException && err.name === "AbortError") return true;
  if (err instanceof Error && err.name === "AbortError") return true;
  return false;
}

async function ensureEngineReachable(): Promise<EngineMode> {
  if (currentMode !== "connecting") {
    return currentMode;
  }
  if (initialProbePromise) {
    return initialProbePromise;
  }

  initialProbePromise = (async () => {
    const url = `${getEngineUrl()}/admin/info`;
    try {
      const res = await fetchWithTimeout(
        url,
        { headers: { Accept: "application/json" } },
        DEFAULT_TIMEOUT_MS
      );
      if (res.ok) {
        setEngineMode("live");
        return "live" as const;
      }
      setEngineMode("live");
      return "live" as const;
    } catch {
      setEngineMode("sandbox");
      return "sandbox" as const;
    } finally {
      initialProbePromise = null;
    }
  })();

  return initialProbePromise;
}

export async function retryLiveConnection(): Promise<EngineMode> {
  currentMode = "connecting";
  initialProbePromise = null;
  return ensureEngineReachable();
}

async function requestOrSandbox<T>(
  path: string,
  options: RequestInit,
  sandboxFallback: () => T
): Promise<T> {
  const mode = await ensureEngineReachable();
  if (mode === "sandbox") {
    return sandboxFallback();
  }

  const url = `${getEngineUrl()}${path}`;
  try {
    const res = await fetchWithTimeout(url, {
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.headers || {}),
      },
    });

    setEngineMode("live");

    if (!res.ok) {
      let errorDetail = `HTTP ${res.status} ${res.statusText}`;
      try {
        const errJson = await res.json();
        if (errJson && typeof errJson === "object") {
          if ("error" in errJson) errorDetail = String(errJson.error);
          else if ("detail" in errJson) errorDetail = String(errJson.detail);
        }
      } catch {
        // ignore parse errors on non-JSON error payloads
      }
      throw new Error(errorDetail);
    }

    return (await res.json()) as T;
  } catch (err: unknown) {
    if (isNetworkFailure(err)) {
      setEngineMode("sandbox");
      return sandboxFallback();
    }
    throw err;
  }
}

export async function fetchAdminInfo(): Promise<AdminInfo> {
  const mode = await ensureEngineReachable();
  if (mode === "sandbox") {
    return getSandboxAdminInfo();
  }

  const url = `${getEngineUrl()}/admin/info`;
  try {
    const res = await fetchWithTimeout(
      url,
      { headers: { Accept: "application/json" } },
      DEFAULT_TIMEOUT_MS
    );
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} ${res.statusText}`);
    }
    setEngineMode("live");
    return (await res.json()) as AdminInfo;
  } catch (err: unknown) {
    if (isNetworkFailure(err)) {
      setEngineMode("sandbox");
      return getSandboxAdminInfo();
    }
    throw err;
  }
}

export async function fetchOverview(): Promise<AdminOverview> {
  return requestOrSandbox<AdminOverview>(
    "/admin/overview",
    {},
    getSandboxOverview
  );
}

export async function fetchHealth(): Promise<HealthResponse> {
  return requestOrSandbox<HealthResponse>("/health", {}, getSandboxHealth);
}

export async function fetchChaos(): Promise<ChaosSnapshot> {
  return requestOrSandbox<ChaosSnapshot>("/admin/chaos", {}, getSandboxChaos);
}

export async function updateChaos(
  config: ChaosConfigUpdate
): Promise<ChaosSnapshot> {
  return requestOrSandbox<ChaosSnapshot>(
    "/admin/chaos",
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    },
    () => updateSandboxChaos(config)
  );
}

export async function resetChaos(): Promise<ChaosSnapshot> {
  return requestOrSandbox<ChaosSnapshot>(
    "/admin/chaos/reset",
    { method: "POST" },
    resetSandboxChaos
  );
}

export async function fetchTraffic(
  prefix?: string,
  limit = 50
): Promise<TrafficLogResponse> {
  const params = new URLSearchParams();
  if (prefix && prefix.trim() !== "") {
    params.set("prefix", prefix.trim());
  }
  params.set("limit", String(limit));
  const query = params.toString() ? `?${params.toString()}` : "";
  return requestOrSandbox<TrafficLogResponse>(`/admin/traffic${query}`, {}, () =>
    getSandboxTraffic(prefix, limit)
  );
}

export async function clearTraffic(): Promise<{ status: string; count: number }> {
  return requestOrSandbox<{ status: string; count: number }>(
    "/admin/traffic",
    { method: "DELETE" },
    clearSandboxTraffic
  );
}

export async function fetchWebhooks(): Promise<{
  subscriptions: WebhookSubscription[];
}> {
  return requestOrSandbox<{ subscriptions: WebhookSubscription[] }>(
    "/admin/webhooks",
    {},
    getSandboxWebhooks
  );
}

export async function createWebhook(data: {
  url: string;
  secret?: string;
  events?: string[];
  enabled?: boolean;
}): Promise<WebhookSubscription> {
  return requestOrSandbox<WebhookSubscription>(
    "/admin/webhooks",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: data.url,
        secret: data.secret || undefined,
        events:
          data.events && data.events.length > 0
            ? data.events
            : ["sep24.transaction.updated"],
        enabled: data.enabled ?? true,
      }),
    },
    () => createSandboxWebhook(data)
  );
}

export async function deleteWebhook(
  id: string
): Promise<{ status: string; id: string }> {
  return requestOrSandbox<{ status: string; id: string }>(
    `/admin/webhooks/${encodeURIComponent(id)}`,
    { method: "DELETE" },
    () => deleteSandboxWebhook(id)
  );
}

export async function fetchDeliveries(
  limit = 50,
  transactionId?: string
): Promise<{ deliveries: WebhookDelivery[] }> {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  if (transactionId && transactionId.trim() !== "") {
    params.set("transaction_id", transactionId.trim());
  }
  return requestOrSandbox<{ deliveries: WebhookDelivery[] }>(
    `/admin/webhooks/deliveries?${params.toString()}`,
    {},
    () => getSandboxDeliveries(limit, transactionId)
  );
}

export async function replayDelivery(id: string): Promise<WebhookDelivery> {
  return requestOrSandbox<WebhookDelivery>(
    `/admin/webhooks/deliveries/${encodeURIComponent(id)}/replay`,
    { method: "POST" },
    () => replaySandboxDelivery(id)
  );
}

export async function probeEndpoint(path: string): Promise<ProbeResult> {
  const baseUrl = getEngineUrl();
  const mode = await ensureEngineReachable();
  if (mode === "sandbox") {
    return simulateSandboxProbe(path, baseUrl);
  }

  const targetUrl = `${baseUrl}${path.startsWith("/") ? path : `/${path}`}`;
  const start = performance.now();
  const timestamp = new Date().toISOString();

  try {
    const res = await fetchWithTimeout(
      targetUrl,
      { method: "GET" },
      12000
    );
    setEngineMode("live");
    const durationMs = Math.round((performance.now() - start) * 100) / 100;
    const headers: Record<string, string> = {};
    res.headers.forEach((value, key) => {
      headers[key] = value;
    });

    const contentType = headers["content-type"] || "";
    const chaosInjected = headers["x-sepbox-chaos-injected"] === "true";

    const text = await res.text();
    const previewText =
      text.length > 8192 ? text.slice(0, 8192) + "\n...[truncated at 8KB]" : text;
    let isJson = false;
    let formattedBody = previewText;
    try {
      const parsed = JSON.parse(previewText);
      formattedBody = JSON.stringify(parsed, null, 2);
      isJson = true;
    } catch {
      isJson = false;
    }

    return {
      url: targetUrl,
      method: "GET",
      status: res.status,
      statusText: res.statusText || (res.status === 200 ? "OK" : ""),
      durationMs,
      headers,
      body: formattedBody,
      isJson,
      timestamp,
      contentType,
      chaosInjected,
    };
  } catch (err: unknown) {
    if (isNetworkFailure(err)) {
      setEngineMode("sandbox");
      return simulateSandboxProbe(path, baseUrl);
    }
    const durationMs = Math.round((performance.now() - start) * 100) / 100;
    const msg = err instanceof Error ? err.message : String(err);
    return {
      url: targetUrl,
      method: "GET",
      status: 0,
      statusText: "Network Error",
      durationMs,
      headers: {},
      body: `Failed to reach endpoint: ${msg}`,
      isJson: false,
      timestamp,
      error: msg,
      chaosInjected: false,
    };
  }
}

export function generateCurl(params: {
  method: string;
  path: string;
  query?: string;
  headers?: Record<string, string>;
  body?: string;
}): string {
  const engineUrl = getEngineUrl();
  const fullPath = params.path.startsWith("/") ? params.path : `/${params.path}`;
  const queryStr =
    params.query && params.query.trim() ? `?${params.query.trim()}` : "";
  const fullUrl = `${engineUrl}${fullPath}${queryStr}`;

  let cmd = `curl -X ${params.method.toUpperCase()} "${fullUrl}"`;
  if (params.headers) {
    for (const [k, v] of Object.entries(params.headers)) {
      if (k.toLowerCase() !== "host" && k.toLowerCase() !== "connection") {
        cmd += ` \\\n  -H "${k}: ${v}"`;
      }
    }
  }
  if (
    params.body &&
    params.method.toUpperCase() !== "GET" &&
    params.method.toUpperCase() !== "HEAD"
  ) {
    cmd += ` \\\n  -d '${params.body.replace(/'/g, "'\\''")}'`;
  }
  return cmd;
}
