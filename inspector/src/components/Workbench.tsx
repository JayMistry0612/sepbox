"use client";

import { useCallback, useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import {
  AdminInfo,
  AdminOverview,
  ChaosSnapshot,
  ProbeResult,
  TrafficEvent,
} from "../types";
import {
  clearTraffic,
  EngineMode,
  fetchAdminInfo,
  fetchOverview,
  fetchTraffic,
  getEngineMode,
  probeEndpoint,
  retryLiveConnection,
  subscribeEngineMode,
} from "../lib/api";
import { isTextInputEvent } from "../lib/keyboard";
import Header from "./Header";
import ChaosPanel from "./ChaosPanel";
import WebhooksPanel from "./WebhooksPanel";
import TrafficPanel from "./TrafficPanel";
import InspectorPane from "./InspectorPane";
import ProbeModal from "./ProbeModal";
import SegmentedControl from "./SegmentedControl";

export default function Workbench() {
  const [engineMode, setEngineMode] = useState<EngineMode>(() => getEngineMode());
  const [adminInfo, setAdminInfo] = useState<AdminInfo | null>(null);
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [activeTab, setActiveTab] = useState<"chaos" | "webhooks">("chaos");

  // Traffic & Inspector state
  const [events, setEvents] = useState<TrafficEvent[]>([]);
  const [selectedEvent, setSelectedEvent] = useState<TrafficEvent | null>(null);
  const [probeCache, setProbeCache] = useState<Record<string, ProbeResult>>({});
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [probingPath, setProbingPath] = useState<string | null>(null);
  const [probingSuite, setProbingSuite] = useState(false);

  // Header dialogs
  const [probeModalOpen, setProbeModalOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);

  useEffect(() => {
    return subscribeEngineMode((mode) => {
      setEngineMode(mode);
    });
  }, []);

  const loadInfo = useCallback(async () => {
    try {
      const info = await fetchAdminInfo();
      setAdminInfo(info);
    } catch {
      // handled via sandbox fallback in api.ts
    }
  }, []);

  // Poll overview (anchor info, chaos state, counts)
  const loadOverview = useCallback(async () => {
    try {
      const data = await fetchOverview();
      setOverview(data);
    } catch {
      // handled via sandbox fallback in api.ts
    }
  }, []);

  // Poll traffic events
  const loadTraffic = useCallback(async () => {
    try {
      const data = await fetchTraffic("", 50);
      setEvents(data.events || []);
    } catch {
      // handled via sandbox fallback in api.ts
    }
  }, []);

  useEffect(() => {
    loadInfo();
    loadOverview();
    loadTraffic();

    if (!autoRefresh) return;
    const interval = setInterval(() => {
      loadOverview();
      loadTraffic();
    }, 2500);
    return () => clearInterval(interval);
  }, [loadInfo, loadOverview, loadTraffic, autoRefresh]);

  const handleRetryConnection = async () => {
    await retryLiveConnection();
    await Promise.all([loadInfo(), loadOverview(), loadTraffic()]);
  };

  // Global keyboard shortcuts (P to pause/resume, Esc to deselect, ? for shortcuts)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.isComposing) {
        return;
      }
      if (e.key === "Escape") {
        if (probeModalOpen || shortcutsOpen) {
          return;
        }
        setSelectedEvent(null);
        return;
      }
      if (isTextInputEvent(e)) {
        return;
      }
      if (e.key === "?" && !e.repeat) {
        e.preventDefault();
        setShortcutsOpen((prev) => !prev);
        return;
      }
      if ((e.key === "p" || e.key === "P") && !e.repeat) {
        e.preventDefault();
        setAutoRefresh((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [probeModalOpen, shortcutsOpen]);

  const chaosArmed = Boolean(overview?.chaos?.enabled);

  const handleChaosUpdated = (newChaos: ChaosSnapshot) => {
    setOverview((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        chaos: newChaos,
      };
    });
  };

  // Fire a single probe
  const handleFireProbe = async (path: string): Promise<ProbeResult> => {
    setProbingPath(path);
    try {
      const res = await probeEndpoint(path);
      setProbeCache((prev) => ({ ...prev, [path]: res }));
      const synthEvent: TrafficEvent = {
        id: `probe-${Date.now()}`,
        request_id: res.headers["x-request-id"],
        timestamp: res.timestamp,
        method: res.method,
        path,
        query: "",
        status_code: res.status,
        duration_ms: res.durationMs,
        content_type: res.contentType,
        chaos_injected: Boolean(res.chaosInjected),
      };
      setSelectedEvent(synthEvent);
      setTimeout(() => {
        loadTraffic();
        loadOverview();
      }, 150);
      return res;
    } finally {
      setProbingPath(null);
    }
  };

  // Execute standard 4-probe suite
  const handleRunProbeSuite = async () => {
    setProbingSuite(true);
    const suite = [
      "/.well-known/stellar.toml",
      "/health",
      "/sep24/info",
      "/sep38/info",
    ];
    try {
      let lastRes: ProbeResult | null = null;
      for (const path of suite) {
        const res = await probeEndpoint(path);
        setProbeCache((prev) => ({ ...prev, [path]: res }));
        lastRes = res;
      }
      await Promise.all([loadTraffic(), loadOverview()]);
      if (lastRes) {
        setSelectedEvent({
          id: `probe-${Date.now()}`,
          request_id: lastRes.headers["x-request-id"],
          timestamp: lastRes.timestamp,
          method: "GET",
          path: "/sep38/info",
          query: "",
          status_code: lastRes.status,
          duration_ms: lastRes.durationMs,
          content_type: lastRes.contentType,
          chaos_injected: Boolean(lastRes.chaosInjected),
        });
      }
    } finally {
      setProbingSuite(false);
    }
  };

  const handleClearTraffic = async () => {
    try {
      await clearTraffic();
      setEvents([]);
      setSelectedEvent(null);
      await loadOverview();
    } catch {
      // ignore
    }
  };

  const reqCount = overview?.counts?.buffered_requests ?? events.length;
  const error5xxCount = events.filter((evt) => evt.status_code >= 500).length;

  // Selected probe result from cache (if any)
  const currentProbeResult = selectedEvent
    ? probeCache[selectedEvent.path] || null
    : null;

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-text-primary font-sans antialiased select-none">
      {/* 1. Top Telemetry Bar (44px / h-11) */}
      <Header
        mode={engineMode}
        adminInfo={adminInfo}
        reqCount={reqCount}
        error5xxCount={error5xxCount}
        chaosArmed={chaosArmed}
        onOpenProbe={() => setProbeModalOpen(true)}
        onOpenShortcuts={() => setShortcutsOpen(true)}
        onRetryConnection={handleRetryConnection}
      />

      {/* 2. Main 3-Pane Master-Detail Workspace */}
      <main className="flex-1 grid grid-cols-1 lg:grid-cols-[336px_minmax(0,1fr)_360px] xl:grid-cols-[344px_minmax(0,1fr)_400px] min-h-[calc(100vh-44px)] divide-y lg:divide-y-0 lg:divide-x divide-border-subtle overflow-hidden">
        {/* Pane 1 — Left Control Bay */}
        <section className="flex flex-col bg-[#0D0D10] overflow-y-auto">
          <div className="p-2.5 bg-canvas border-b border-border-subtle shrink-0">
            <SegmentedControl
              options={[
                { label: chaosArmed ? "Chaos •" : "Chaos", value: "chaos" },
                { label: "Webhooks", value: "webhooks" },
              ]}
              value={activeTab}
              onChange={(val) => setActiveTab(val as "chaos" | "webhooks")}
              className="w-full grid grid-cols-2"
              ariaLabel="Control bay mode"
            />
          </div>

          {activeTab === "chaos" ? (
            <ChaosPanel
              initialChaos={overview?.chaos ?? null}
              onChaosUpdated={handleChaosUpdated}
            />
          ) : (
            <WebhooksPanel onRefreshOverview={loadOverview} />
          )}
        </section>

        {/* Pane 2 — Center Live Traffic Stream */}
        <section className="flex flex-col min-w-0 bg-panel overflow-hidden">
          <TrafficPanel
            events={events}
            selectedEventId={selectedEvent?.id ?? null}
            onSelectEvent={(evt) => setSelectedEvent(evt)}
            onFireProbe={handleFireProbe}
            onRunProbeSuite={handleRunProbeSuite}
            onClearTraffic={handleClearTraffic}
            autoRefresh={autoRefresh}
            onToggleAutoRefresh={() => setAutoRefresh(!autoRefresh)}
            probingSuite={probingSuite}
            probingPath={probingPath}
          />
        </section>

        {/* Pane 3 — Right Docked Inspector Pane */}
        <section className="flex flex-col bg-[#0D0D10] overflow-hidden">
          <InspectorPane
            event={selectedEvent}
            probeResult={currentProbeResult}
            anchor={overview?.anchor ?? null}
            onClose={() => setSelectedEvent(null)}
            onFireProbe={handleFireProbe}
          />
        </section>
      </main>

      {/* Endpoint Probe Modal (Radix Dialog) */}
      <ProbeModal
        open={probeModalOpen}
        onOpenChange={setProbeModalOpen}
        onRunProbe={handleFireProbe}
      />

      {/* Keyboard Shortcuts Modal (Radix Dialog) */}
      <Dialog.Root open={shortcutsOpen} onOpenChange={setShortcutsOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/75" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-sm -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-md border border-border-strong bg-panel text-text-primary focus:outline-none">
            <div className="flex h-10 items-center justify-between border-b border-border-subtle bg-canvas px-3.5">
              <Dialog.Title className="font-sans text-xs font-semibold text-text-primary">
                Keyboard Shortcuts
              </Dialog.Title>
              <Dialog.Description className="sr-only">
                Global workbench keyboard shortcuts for navigation and filtering.
              </Dialog.Description>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Close shortcuts dialog"
                  className="inline-flex h-6 w-6 items-center justify-center rounded-[4px] text-text-secondary hover:bg-elevated hover:text-text-primary"
                >
                  <X className="h-3.5 w-3.5" strokeWidth={1.75} />
                </button>
              </Dialog.Close>
            </div>
            <div className="divide-y divide-border-subtle bg-panel text-xs">
              {[
                { key: "/", desc: "Focus traffic search filter" },
                { key: "P", desc: "Pause or resume live polling" },
                { key: "Esc", desc: "Deselect event or close dialog" },
                { key: "?", desc: "Toggle keyboard shortcuts" },
              ].map((item) => (
                <div
                  key={item.key}
                  className="flex items-center justify-between px-3.5 py-2.5"
                >
                  <span className="font-sans text-text-secondary">
                    {item.desc}
                  </span>
                  <kbd className="rounded-[3px] border border-border-strong bg-canvas px-1.5 py-0.5 font-mono text-[11px] text-text-primary">
                    {item.key}
                  </kbd>
                </div>
              ))}
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
