export type StellarEntityKind = "account" | "contract" | "tx";

export interface DecodedSep10Jwt {
  raw: string;
  source: "header" | "body";
  sub: string | null;
  iss: string | null;
  exp: number | null;
  iat: number | null;
  jti: string | null;
  isExpired: boolean | null;
  expiresAtIso: string | null;
  expiresLabel: "VALID" | "EXPIRED" | "NO EXP";
}

export interface StellarArtifactEntity {
  kind: StellarEntityKind;
  value: string;
  shortLabel: string;
  explorerUrl: string;
}

export interface StellarArtifacts {
  jwt: DecodedSep10Jwt | null;
  entities: StellarArtifactEntity[];
}

const STELLAR_EXPERT_TESTNET_BASE = "https://stellar.expert/explorer/testnet";
const BASE64URL_SEGMENT_RE = /^[A-Za-z0-9_-]+$/;
const STELLAR_ACCOUNT_RE = /(?:^|[^A-Za-z0-9])(G[A-Z2-7]{55})(?![A-Za-z0-9])/g;
const SOROBAN_CONTRACT_RE = /(?:^|[^A-Za-z0-9])(C[A-Z2-7]{55})(?![A-Za-z0-9])/g;
const TX_HASH_RE = /(?:^|[^A-Za-z0-9])([A-Fa-f0-9]{64})(?![A-Za-z0-9])/g;
const FALLBACK_BODY_JWT_RE =
  /"token"\s*:\s*"([A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*)"/;
const MAX_ARTIFACTS = 12;

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function decodeBase64UrlToUtf8(segment: string): string | null {
  if (!segment || !BASE64URL_SEGMENT_RE.test(segment)) {
    return null;
  }
  const base64 = segment.replace(/-/g, "+").replace(/_/g, "/");
  const remainder = base64.length % 4;
  if (remainder === 1) {
    return null;
  }
  const padded = remainder === 0 ? base64 : base64 + "=".repeat(4 - remainder);

  try {
    const binary = atob(padded);
    const bytes = Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return null;
  }
}

export function decodeSep10JwtPayload(
  token: string,
  source: "header" | "body",
  nowMs: number = Date.now()
): DecodedSep10Jwt | null {
  const trimmed = token.trim();
  const parts = trimmed.split(".");
  if (parts.length !== 3) {
    return null;
  }

  const [headerSeg, payloadSeg] = parts;
  const headerText = decodeBase64UrlToUtf8(headerSeg);
  const payloadText = decodeBase64UrlToUtf8(payloadSeg);
  if (!headerText || !payloadText) {
    return null;
  }

  let headerJson: unknown;
  let payloadJson: unknown;
  try {
    headerJson = JSON.parse(headerText);
    payloadJson = JSON.parse(payloadText);
  } catch {
    return null;
  }

  if (!isPlainRecord(headerJson) || !isPlainRecord(payloadJson)) {
    return null;
  }

  const sub = typeof payloadJson.sub === "string" && payloadJson.sub.trim()
    ? payloadJson.sub.trim()
    : null;
  const iss = typeof payloadJson.iss === "string" && payloadJson.iss.trim()
    ? payloadJson.iss.trim()
    : null;
  const jti = typeof payloadJson.jti === "string" && payloadJson.jti.trim()
    ? payloadJson.jti.trim()
    : null;
  const exp =
    typeof payloadJson.exp === "number" && Number.isFinite(payloadJson.exp)
      ? payloadJson.exp
      : null;
  const iat =
    typeof payloadJson.iat === "number" && Number.isFinite(payloadJson.iat)
      ? payloadJson.iat
      : null;

  let isExpired: boolean | null = null;
  let expiresAtIso: string | null = null;
  let expiresLabel: DecodedSep10Jwt["expiresLabel"] = "NO EXP";

  if (exp !== null) {
    const expMs = exp * 1000;
    const expDate = new Date(expMs);
    if (!Number.isNaN(expDate.getTime())) {
      expiresAtIso = expDate.toISOString();
    }
    isExpired = expMs <= nowMs;
    expiresLabel = isExpired ? "EXPIRED" : "VALID";
  }

  return {
    raw: trimmed,
    source,
    sub,
    iss,
    exp,
    iat,
    jti,
    isExpired,
    expiresAtIso,
    expiresLabel,
  };
}

export function extractSep10Jwt(params: {
  headers?: Record<string, string>;
  body?: string;
  nowMs?: number;
}): DecodedSep10Jwt | null {
  if (params.headers) {
    for (const [key, value] of Object.entries(params.headers)) {
      if (key.toLowerCase() === "authorization") {
        const match = /^\s*Bearer\s+([^\s]+)\s*$/i.exec(value);
        if (match?.[1]) {
          const decoded = decodeSep10JwtPayload(
            match[1],
            "header",
            params.nowMs
          );
          if (decoded) {
            return decoded;
          }
        }
      }
    }
  }

  if (params.body) {
    try {
      const parsed: unknown = JSON.parse(params.body);
      if (isPlainRecord(parsed) && typeof parsed.token === "string") {
        const decoded = decodeSep10JwtPayload(
          parsed.token,
          "body",
          params.nowMs
        );
        if (decoded) {
          return decoded;
        }
      }
    } catch {
      const fallbackMatch = FALLBACK_BODY_JWT_RE.exec(params.body);
      if (fallbackMatch?.[1]) {
        const decoded = decodeSep10JwtPayload(
          fallbackMatch[1],
          "body",
          params.nowMs
        );
        if (decoded) {
          return decoded;
        }
      }
    }
  }

  return null;
}

export function formatShortArtifact(
  value: string,
  kind: StellarEntityKind
): string {
  if (kind === "tx") {
    return value.length > 14 ? `${value.slice(0, 6)}...${value.slice(-6)}` : value;
  }
  return value.length > 10 ? `${value.slice(0, 4)}...${value.slice(-4)}` : value;
}

export function formatShortJwtSubject(sub: string): string {
  const colonIdx = sub.indexOf(":");
  if (colonIdx > 0) {
    const account = sub.slice(0, colonIdx);
    const memo = sub.slice(colonIdx + 1);
    const shortAcct =
      account.length > 10
        ? `${account.slice(0, 4)}...${account.slice(-4)}`
        : account;
    return `${shortAcct}:${memo}`;
  }
  if (sub.length > 16) {
    return `${sub.slice(0, 4)}...${sub.slice(-4)}`;
  }
  return sub;
}

function buildExplorerUrl(kind: StellarEntityKind, value: string): string {
  return `${STELLAR_EXPERT_TESTNET_BASE}/${kind}/${encodeURIComponent(value)}`;
}

function scanMatches(
  text: string,
  regex: RegExp,
  kind: StellarEntityKind,
  seen: Set<string>,
  out: StellarArtifactEntity[]
): void {
  if (!text || out.length >= MAX_ARTIFACTS) {
    return;
  }
  regex.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = regex.exec(text)) !== null) {
    const rawValue = match[1];
    if (!rawValue) continue;
    const normalized = kind === "tx" ? rawValue.toLowerCase() : rawValue;
    const dedupeKey = `${kind}:${normalized}`;
    if (seen.has(dedupeKey)) {
      continue;
    }
    seen.add(dedupeKey);
    out.push({
      kind,
      value: normalized,
      shortLabel: formatShortArtifact(normalized, kind),
      explorerUrl: buildExplorerUrl(kind, normalized),
    });
    if (out.length >= MAX_ARTIFACTS) {
      break;
    }
  }
}

export function extractStellarArtifacts(params: {
  path?: string;
  query?: string;
  url?: string;
  headers?: Record<string, string>;
  body?: string;
  nowMs?: number;
}): StellarArtifacts {
  const jwt = extractSep10Jwt({
    headers: params.headers,
    body: params.body,
    nowMs: params.nowMs,
  });

  const sources: string[] = [];
  if (params.path) sources.push(params.path);
  if (params.query) sources.push(params.query);
  if (params.url) sources.push(params.url);

  if (params.headers) {
    for (const [key, val] of Object.entries(params.headers)) {
      if (key.toLowerCase() === "authorization") continue;
      sources.push(val);
    }
  }

  if (params.body) {
    const sanitizedBody = jwt?.raw
      ? params.body.replace(jwt.raw, "")
      : params.body;
    sources.push(sanitizedBody);
  }

  if (jwt?.sub) sources.push(jwt.sub);
  if (jwt?.jti) sources.push(jwt.jti);

  const seen = new Set<string>();
  const entities: StellarArtifactEntity[] = [];

  for (const text of sources) {
    scanMatches(text, STELLAR_ACCOUNT_RE, "account", seen, entities);
    scanMatches(text, SOROBAN_CONTRACT_RE, "contract", seen, entities);
    scanMatches(text, TX_HASH_RE, "tx", seen, entities);
    if (entities.length >= MAX_ARTIFACTS) {
      break;
    }
  }

  return { jwt, entities };
}
