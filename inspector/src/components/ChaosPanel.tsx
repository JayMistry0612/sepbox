"use client";

import { useEffect, useState } from "react";
import { Zap } from "lucide-react";
import { ChaosConfigUpdate, ChaosSnapshot } from "../types";
import { resetChaos, updateChaos } from "../lib/api";
import { cn } from "../lib/cn";
import Switch from "./Switch";
import SegmentedControl from "./SegmentedControl";
import Slider from "./Slider";

interface ChaosPanelProps {
  initialChaos: ChaosSnapshot | null;
  onChaosUpdated: (newChaos: ChaosSnapshot) => void;
}

const PREFIX_OPTIONS = [
  { label: "/sep", value: "/sep" },
  { label: "/sep24", value: "/sep24" },
  { label: "/sep38", value: "/sep38" },
  { label: "/sep12", value: "/sep12" },
  { label: "/auth", value: "/auth" },
];

const STATUS_OPTIONS = [
  { label: "429", value: 429 },
  { label: "500", value: 500 },
  { label: "502", value: 502 },
  { label: "503", value: 503 },
  { label: "504", value: 504 },
];

export default function ChaosPanel({
  initialChaos,
  onChaosUpdated,
}: ChaosPanelProps) {
  const [enabled, setEnabled] = useState(false);
  const [targetPrefix, setTargetPrefix] = useState("/sep");
  const [errorStatus, setErrorStatus] = useState(503);
  const [latencyMs, setLatencyMs] = useState(0);
  const [errorRate, setErrorRate] = useState(0.0);
  const [corruptJson, setCorruptJson] = useState(false);
  const [errorMessage, setErrorMessage] = useState(
    "Injected SEPBox chaos fault"
  );

  const [applying, setApplying] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  useEffect(() => {
    if (initialChaos) {
      setEnabled(initialChaos.enabled);
      setTargetPrefix(initialChaos.target_prefix);
      setErrorStatus(initialChaos.error_status);
      setLatencyMs(initialChaos.latency_ms);
      setErrorRate(initialChaos.error_rate);
      setCorruptJson(initialChaos.corrupt_json);
      setErrorMessage(initialChaos.error_message);
    }
  }, [initialChaos]);

  const isDirty = Boolean(
    initialChaos &&
      (enabled !== initialChaos.enabled ||
        targetPrefix !== initialChaos.target_prefix ||
        errorStatus !== initialChaos.error_status ||
        latencyMs !== initialChaos.latency_ms ||
        Math.abs(errorRate - initialChaos.error_rate) > 0.001 ||
        corruptJson !== initialChaos.corrupt_json ||
        errorMessage !== initialChaos.error_message)
  );

  const isArmed = Boolean(initialChaos?.enabled);

  const handleApply = async (override?: Partial<ChaosConfigUpdate>) => {
    setApplying(true);
    setFeedback(null);
    try {
      const payload: ChaosConfigUpdate = {
        enabled: override?.enabled ?? enabled,
        target_prefix: override?.target_prefix ?? targetPrefix,
        latency_ms: override?.latency_ms ?? latencyMs,
        error_rate: override?.error_rate ?? errorRate,
        error_status: override?.error_status ?? errorStatus,
        error_message: override?.error_message ?? errorMessage,
        corrupt_json: override?.corrupt_json ?? corruptJson,
      };
      const res = await updateChaos(payload);
      onChaosUpdated(res);
      setFeedback("Rules applied.");
      setTimeout(() => setFeedback(null), 2200);
    } catch (err: unknown) {
      setFeedback(
        `Apply failed: ${err instanceof Error ? err.message : String(err)}`
      );
    } finally {
      setApplying(false);
    }
  };

  const handleReset = async () => {
    setResetting(true);
    setFeedback(null);
    try {
      const res = await resetChaos();
      onChaosUpdated(res);
      setEnabled(res.enabled);
      setTargetPrefix(res.target_prefix);
      setErrorStatus(res.error_status);
      setLatencyMs(res.latency_ms);
      setErrorRate(res.error_rate);
      setCorruptJson(res.corrupt_json);
      setErrorMessage(res.error_message);
      setFeedback("Reset to idle.");
      setTimeout(() => setFeedback(null), 2200);
    } catch (err: unknown) {
      setFeedback(
        `Reset failed: ${err instanceof Error ? err.message : String(err)}`
      );
    } finally {
      setResetting(false);
    }
  };

  const applyPreset = (
    type: "sep24_outage" | "slow_anchor" | "corrupt_sep38"
  ) => {
    if (type === "sep24_outage") {
      const update: Partial<ChaosConfigUpdate> = {
        enabled: true,
        target_prefix: "/sep24",
        error_status: 503,
        error_rate: 1.0,
        latency_ms: 0,
        corrupt_json: false,
        error_message: "SEP-24 Service Outage: Injected Chaos Fault",
      };
      setEnabled(true);
      setTargetPrefix("/sep24");
      setErrorStatus(503);
      setErrorRate(1.0);
      setLatencyMs(0);
      setCorruptJson(false);
      setErrorMessage("SEP-24 Service Outage: Injected Chaos Fault");
      handleApply(update);
    } else if (type === "slow_anchor") {
      const update: Partial<ChaosConfigUpdate> = {
        enabled: true,
        target_prefix: "/sep",
        latency_ms: 1200,
        error_rate: 0.0,
        corrupt_json: false,
        error_status: 503,
        error_message: "Injected SEPBox chaos fault",
      };
      setEnabled(true);
      setTargetPrefix("/sep");
      setLatencyMs(1200);
      setErrorRate(0.0);
      setCorruptJson(false);
      handleApply(update);
    } else if (type === "corrupt_sep38") {
      const update: Partial<ChaosConfigUpdate> = {
        enabled: true,
        target_prefix: "/sep38",
        corrupt_json: true,
        latency_ms: 0,
        error_rate: 0.0,
        error_status: 503,
        error_message: "Injected SEPBox chaos fault",
      };
      setEnabled(true);
      setTargetPrefix("/sep38");
      setCorruptJson(true);
      setLatencyMs(0);
      setErrorRate(0.0);
      handleApply(update);
    }
  };

  return (
    <div className="flex flex-1 flex-col bg-panel text-text-primary font-sans text-xs divide-y divide-border-subtle">
      {/* 1. Master Fault Toggle */}
      <div
        className={cn(
          "px-3.5 py-3 transition-colors",
          isArmed && "border-l-2 border-l-chaos-armed bg-chaos-armed/[0.04]"
        )}
      >
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="font-sans text-xs font-semibold text-text-primary">
                Fault Injection
              </span>
              <span
                className={cn(
                  "rounded-[3px] border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider",
                  isArmed
                    ? "border-chaos-armed/40 bg-chaos-armed/10 text-chaos-armed"
                    : "border-border-subtle bg-canvas text-text-muted"
                )}
              >
                {isArmed ? "ARMED" : "IDLE"}
              </span>
            </div>
            <p className="mt-0.5 font-sans text-[11px] text-text-secondary">
              Inject latency, HTTP outages & truncated JSON
            </p>
          </div>
          <Switch
            checked={enabled}
            onChange={(val) => setEnabled(val)}
            armedColor={isArmed || enabled}
            label="Toggle Fault Injection"
          />
        </div>
      </div>

      {/* 2. 3 Compact One-Click Presets */}
      <div className="px-3.5 py-3 space-y-2">
        <span className="block font-sans text-[10px] font-medium uppercase tracking-wider text-text-muted">
          Presets
        </span>
        <div className="grid grid-cols-3 gap-1.5">
          <button
            type="button"
            onClick={() => applyPreset("slow_anchor")}
            className="flex h-7 items-center justify-center gap-1 rounded-[4px] border border-border-subtle bg-canvas px-1.5 font-sans text-[11px] font-medium text-text-primary transition-colors hover:border-border-strong hover:bg-elevated cursor-pointer"
          >
            <Zap
              className="h-3 w-3 shrink-0 text-text-muted"
              strokeWidth={1.75}
            />
            <span className="truncate">Slow 1.2s</span>
          </button>

          <button
            type="button"
            onClick={() => applyPreset("sep24_outage")}
            className="flex h-7 items-center justify-center gap-1 rounded-[4px] border border-border-subtle bg-canvas px-1.5 font-sans text-[11px] font-medium text-text-primary transition-colors hover:border-border-strong hover:bg-elevated cursor-pointer"
          >
            <Zap
              className="h-3 w-3 shrink-0 text-text-muted"
              strokeWidth={1.75}
            />
            <span className="truncate">503 Outage</span>
          </button>

          <button
            type="button"
            onClick={() => applyPreset("corrupt_sep38")}
            className="flex h-7 items-center justify-center gap-1 rounded-[4px] border border-border-subtle bg-canvas px-1.5 font-sans text-[11px] font-medium text-text-primary transition-colors hover:border-border-strong hover:bg-elevated cursor-pointer"
          >
            <Zap
              className="h-3 w-3 shrink-0 text-text-muted"
              strokeWidth={1.75}
            />
            <span className="truncate">Corrupt JSON</span>
          </button>
        </div>
      </div>

      {/* 3. Target Route Prefix & HTTP Status */}
      <div className="px-3.5 py-3 space-y-2.5">
        <div>
          <div className="mb-1.5 flex items-center justify-between">
            <span className="font-sans text-[10px] font-medium uppercase tracking-wider text-text-muted">
              Target Route Prefix
            </span>
            <span className="font-mono text-[10px] text-text-muted">
              prefix
            </span>
          </div>
          <SegmentedControl
            options={PREFIX_OPTIONS}
            value={targetPrefix}
            onChange={(val) => setTargetPrefix(String(val))}
            className="w-full justify-between"
            ariaLabel="Chaos target route prefix"
          />
        </div>

        <div>
          <div className="mb-1.5 flex items-center justify-between">
            <span className="font-sans text-[10px] font-medium uppercase tracking-wider text-text-muted">
              Injected Status
            </span>
            <span className="font-mono text-[10px] text-text-muted">HTTP</span>
          </div>
          <SegmentedControl
            options={STATUS_OPTIONS}
            value={errorStatus}
            onChange={(val) => setErrorStatus(Number(val))}
            className="w-full justify-between"
            ariaLabel="Injected HTTP status code"
          />
        </div>
      </div>

      {/* 4. Artificial Latency (Flat Section) */}
      <div className="px-3.5 py-3 space-y-1">
        <div className="flex items-baseline justify-between">
          <span className="font-sans text-[10px] font-medium uppercase tracking-wider text-text-secondary">
            Artificial Latency
          </span>
          <span className="mono-data text-xs font-semibold text-text-primary">
            {latencyMs} ms
          </span>
        </div>
        <div className="px-0.5">
          <Slider
            min={0}
            max={5000}
            step={50}
            value={latencyMs}
            onChange={(val) => setLatencyMs(val)}
            armedColor={isArmed}
            ariaLabel="Artificial latency in milliseconds"
          />
        </div>
        <div className="flex justify-between font-mono text-[10px] text-text-muted tabular-nums">
          <span>0 ms</span>
          <span>2500 ms</span>
          <span>5000 ms</span>
        </div>
      </div>

      {/* 5. Failure Rate (Flat Section) */}
      <div className="px-3.5 py-3 space-y-1">
        <div className="flex items-baseline justify-between">
          <span className="font-sans text-[10px] font-medium uppercase tracking-wider text-text-secondary">
            Failure Rate
          </span>
          <span className="mono-data text-xs font-semibold text-text-primary">
            {Math.round(errorRate * 100)}%
          </span>
        </div>
        <div className="px-0.5">
          <Slider
            min={0}
            max={1}
            step={0.05}
            value={errorRate}
            onChange={(val) => setErrorRate(val)}
            armedColor={isArmed}
            ariaLabel="Failure rate percentage"
          />
        </div>
        <div className="flex justify-between font-mono text-[10px] text-text-muted tabular-nums">
          <span>0%</span>
          <span>50%</span>
          <span>100%</span>
        </div>
      </div>

      {/* 6. Truncate / Corrupt JSON (Flat Section) */}
      <div className="flex items-center justify-between gap-3 px-3.5 py-3">
        <div className="min-w-0">
          <span className="block font-sans text-xs font-medium text-text-primary">
            Truncate / Corrupt JSON
          </span>
          <span className="block font-sans text-[10px] text-text-muted">
            Emit malformed payload to test client parsers
          </span>
        </div>
        <Switch
          checked={corruptJson}
          onChange={(val) => setCorruptJson(val)}
          armedColor={isArmed || corruptJson}
          label="Toggle Corrupt JSON"
        />
      </div>

      {/* 7. Injected Error Message + Primary Apply / Reset */}
      <div className="px-3.5 py-3 space-y-3">
        <div>
          <label className="mb-1.5 block font-sans text-[10px] font-medium uppercase tracking-wider text-text-muted">
            Injected Error Message
          </label>
          <input
            type="text"
            value={errorMessage}
            onChange={(e) => setErrorMessage(e.target.value)}
            className="h-7 w-full rounded-[4px] border border-border-subtle bg-canvas px-2.5 font-mono text-[11px] text-text-primary focus:border-border-strong focus:outline-none transition-colors"
          />
        </div>

        {feedback && (
          <div
            className={cn(
              "font-mono text-[11px]",
              isArmed ? "text-chaos-armed" : "text-text-secondary"
            )}
          >
            {feedback}
          </div>
        )}

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => handleApply()}
            disabled={applying}
            className={cn(
              "h-7 flex-1 rounded-[4px] border px-3 font-sans text-xs transition-colors disabled:opacity-50 cursor-pointer",
              isDirty
                ? "border-chaos-armed bg-chaos-armed text-[#09090B] font-semibold hover:bg-chaos-armed/90"
                : isArmed
                ? "border-chaos-armed/50 bg-chaos-armed/15 text-chaos-armed font-medium hover:bg-chaos-armed/25"
                : "border-[#F2F2EE] bg-[#F2F2EE] text-[#09090B] font-semibold hover:bg-white"
            )}
          >
            {applying
              ? "Applying..."
              : isDirty
              ? "Apply Rules *"
              : "Apply Rules"}
          </button>
          <button
            type="button"
            onClick={handleReset}
            disabled={resetting}
            className="h-7 rounded-[4px] border border-border-subtle bg-canvas px-3 font-sans text-xs text-text-secondary transition-colors hover:border-border-strong hover:bg-elevated hover:text-text-primary disabled:opacity-50 cursor-pointer"
          >
            {resetting ? "Resetting..." : "Reset"}
          </button>
        </div>
      </div>
    </div>
  );
}
