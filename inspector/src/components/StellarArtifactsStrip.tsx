"use client";

import { useEffect, useRef, useState } from "react";
import { Check, Copy, ExternalLink } from "lucide-react";
import {
  formatShortJwtSubject,
  StellarArtifacts,
  StellarEntityKind,
} from "../lib/stellar";
import { cn } from "../lib/cn";

interface StellarArtifactsStripProps {
  artifacts: StellarArtifacts;
}

function getKindLabel(kind: StellarEntityKind): string {
  switch (kind) {
    case "account":
      return "ACCT";
    case "contract":
      return "CONTRACT";
    case "tx":
      return "TX";
  }
}

export default function StellarArtifactsStrip({
  artifacts,
}: StellarArtifactsStripProps) {
  const { jwt, entities } = artifacts;
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  if (!jwt && entities.length === 0) {
    return null;
  }

  const handleCopy = (id: string, value: string) => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(value);
    }
    setCopiedId(id);
    if (timerRef.current) {
      clearTimeout(timerRef.current);
    }
    timerRef.current = setTimeout(() => {
      setCopiedId((current) => (current === id ? null : current));
    }, 1800);
  };

  const summaryParts: string[] = [];
  if (jwt) summaryParts.push("SEP-10 JWT");
  if (entities.length > 0) {
    summaryParts.push(
      `${entities.length} ${entities.length === 1 ? "ENTITY" : "ENTITIES"}`
    );
  }

  return (
    <div className="shrink-0 max-h-32 overflow-y-auto border-b border-border-subtle bg-[#0B0B0E] px-3 py-2 space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="font-sans text-[10px] font-medium uppercase tracking-wider text-text-muted">
          Stellar Artifacts
        </span>
        <span className="font-mono text-[9px] uppercase tracking-wider text-text-muted tabular-nums">
          {summaryParts.join(" · ")}
        </span>
      </div>

      {jwt && (
        <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
          <span
            title={`Decoded client-side from ${jwt.source}`}
            className="inline-flex h-5 items-center rounded-[3px] border border-border-subtle bg-panel px-1.5 text-[9px] font-semibold uppercase tracking-wider text-text-secondary"
          >
            JWT
          </span>

          <span
            title={
              jwt.expiresAtIso
                ? `${jwt.isExpired ? "Expired" : "Expires"} ${jwt.expiresAtIso}`
                : "No exp claim in JWT payload"
            }
            className={cn(
              "inline-flex h-5 items-center rounded-[3px] border px-1.5 text-[9px] font-semibold uppercase tracking-wider",
              jwt.isExpired === false
                ? "border-status-2xx/35 bg-status-2xx/10 text-status-2xx"
                : jwt.isExpired === true
                ? "border-status-4xx/35 bg-status-4xx/10 text-status-4xx"
                : "border-border-subtle bg-panel text-text-muted"
            )}
          >
            {jwt.expiresLabel}
          </span>

          {jwt.sub && (
            <button
              type="button"
              onClick={() => handleCopy("jwt-sub", jwt.sub!)}
              title={`Copy JWT sub: ${jwt.sub}`}
              className="inline-flex h-5 items-center gap-1 rounded-[3px] border border-border-subtle bg-panel px-1.5 text-[10px] transition-colors hover:border-border-strong hover:bg-elevated cursor-pointer"
            >
              <span className="text-[9px] uppercase tracking-wider text-text-muted">
                sub
              </span>
              <span className="mono-data text-text-primary">
                {formatShortJwtSubject(jwt.sub)}
              </span>
              {copiedId === "jwt-sub" ? (
                <Check className="h-2.5 w-2.5 text-status-2xx" strokeWidth={1.75} />
              ) : (
                <Copy className="h-2.5 w-2.5 text-text-muted" strokeWidth={1.75} />
              )}
            </button>
          )}

          {jwt.iss && (
            <span
              title={`Issuer: ${jwt.iss}`}
              className="inline-flex h-5 max-w-[175px] items-center gap-1 rounded-[3px] border border-border-subtle bg-panel px-1.5 text-[10px]"
            >
              <span className="shrink-0 text-[9px] uppercase tracking-wider text-text-muted">
                iss
              </span>
              <span className="mono-data truncate text-text-secondary">
                {jwt.iss}
              </span>
            </span>
          )}
        </div>
      )}

      {entities.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
          {entities.map((entity) => {
            const copyKey = `${entity.kind}:${entity.value}`;
            const isCopied = copiedId === copyKey;
            return (
              <div
                key={copyKey}
                className="inline-flex h-5 items-center overflow-hidden rounded-[3px] border border-border-subtle bg-panel transition-colors hover:border-border-strong"
              >
                <button
                  type="button"
                  onClick={() => handleCopy(copyKey, entity.value)}
                  title={`Copy ${entity.kind}: ${entity.value}`}
                  className="inline-flex h-full items-center gap-1 px-1.5 transition-colors hover:bg-elevated cursor-pointer"
                >
                  <span className="text-[9px] uppercase tracking-wider text-text-muted">
                    {getKindLabel(entity.kind)}
                  </span>
                  <span className="mono-data text-text-primary">
                    {entity.shortLabel}
                  </span>
                  {isCopied ? (
                    <Check
                      className="h-2.5 w-2.5 text-status-2xx"
                      strokeWidth={1.75}
                    />
                  ) : (
                    <Copy
                      className="h-2.5 w-2.5 text-text-muted"
                      strokeWidth={1.75}
                    />
                  )}
                </button>
                <a
                  href={entity.explorerUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={`Open ${entity.kind} ${entity.value} on Stellar Expert Testnet`}
                  title={`Open on Stellar Expert Testnet (${entity.kind})`}
                  className="inline-flex h-full items-center border-l border-border-subtle px-1.5 text-text-muted transition-colors hover:bg-elevated hover:text-text-primary"
                >
                  <ExternalLink className="h-2.5 w-2.5" strokeWidth={1.75} />
                </a>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
