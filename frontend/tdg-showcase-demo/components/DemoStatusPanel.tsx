"use client";

import { useEffect, useState } from "react";
import { Activity, Database, Server, Waves, type LucideIcon } from "lucide-react";
import { CompanionMode } from "@/data/demoCompanion";
import { fetchHealth } from "@/lib/api-client";
import { cx } from "@/lib/utils";

type StatusState = {
  connected: boolean;
  source: "Backend" | "Demo fallback";
  activeConversationSessions: number;
};

const fallbackStatus: StatusState = {
  connected: false,
  source: "Demo fallback",
  activeConversationSessions: 0
};

export function DemoStatusPanel({
  mode = "Shallow",
  variant = "light"
}: {
  mode?: CompanionMode;
  variant?: "light" | "dark";
}) {
  const [status, setStatus] = useState<StatusState>(fallbackStatus);

  useEffect(() => {
    let active = true;

    async function loadStatus() {
      try {
        const health = await fetchHealth();
        if (!active) return;

        setStatus({
          connected: health.status === "ok",
          source: "Backend",
          activeConversationSessions: health.activeConversationSessions
        });
      } catch {
        if (!active) return;
        setStatus(fallbackStatus);
      }
    }

    loadStatus();
    const timer = window.setInterval(loadStatus, 8000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const dark = variant === "dark";

  return (
    <details
      className={cx(
        "fixed right-4 top-4 z-20 w-[min(16rem,calc(100vw-2rem))] rounded-full border shadow-[0_14px_50px_rgba(15,50,70,0.14)] backdrop-blur-2xl open:rounded-[1.2rem]",
        dark
          ? "border-sky-100/14 bg-sky-950/24 text-sky-50"
          : "border-white/62 bg-white/56 text-ink"
      )}
    >
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-3 py-2 text-xs font-semibold">
        <div className="flex items-center gap-2">
          <span
            className={cx(
              "h-2.5 w-2.5 rounded-full",
              status.connected ? "bg-reef/16 text-reef" : "bg-amber-200/42 text-amber-800"
            )}
          >
            <span
              className={cx(
                "block h-2.5 w-2.5 rounded-full",
                status.connected ? "bg-emerald-400 shadow-[0_0_14px_rgba(52,211,153,0.72)]" : "bg-amber-400"
              )}
            />
          </span>
          <span className={dark ? "text-sky-50/74" : "text-ink/58"}>Demo details</span>
        </div>
        <Server aria-hidden="true" className={cx("h-3.5 w-3.5", dark ? "text-sky-50/46" : "text-ink/34")} />
      </summary>

      <div className="grid grid-cols-2 gap-2 border-t border-white/14 px-3 pb-3 pt-2 text-xs">
        <p className="col-span-2 text-xs font-semibold">
          {status.connected ? "Local backend connected" : "Fallback mode"}
        </p>
        <StatusChip icon={Activity} label="Backend" value={status.connected ? "Connected" : "Unavailable"} />
        <StatusChip icon={Database} label="Data source" value={status.source} />
        <StatusChip icon={Waves} label="Active sessions" value={String(status.activeConversationSessions)} />
        <StatusChip className="col-span-2" label="Current companion mode" value={mode} />
      </div>
    </details>
  );
}

function StatusChip({
  icon: Icon,
  label,
  value,
  className
}: {
  icon?: LucideIcon;
  label: string;
  value: string;
  className?: string;
}) {
  return (
    <div className={cx("rounded-xl border border-white/18 bg-white/14 px-2.5 py-2", className)}>
      <p className="flex items-center gap-1.5 text-[0.68rem] font-semibold uppercase tracking-normal opacity-[0.55]">
        {Icon && <Icon aria-hidden="true" className="h-3 w-3" />}
        {label}
      </p>
      <p className="mt-1 text-xs font-semibold">{value}</p>
    </div>
  );
}
