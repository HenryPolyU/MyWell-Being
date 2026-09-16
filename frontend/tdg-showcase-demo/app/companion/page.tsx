"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Compass, Waves } from "lucide-react";
import { CompanionChat } from "@/components/CompanionChat";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { DiveTransition } from "@/components/DiveTransition";
import { MirrorPanel } from "@/components/MirrorPanel";
import { OceanScene } from "@/components/OceanScene";
import { CompanionMode } from "@/data/demoCompanion";
import { MirrorReport, fallbackReport } from "@/data/demoReport";
import { saveDepth } from "@/lib/demo-state";
import { cx } from "@/lib/utils";

export default function CompanionPage() {
  const [depth, setDepth] = useState<CompanionMode>("Shallow");
  const [diveActive, setDiveActive] = useState(false);
  function chooseDepth(nextDepth: CompanionMode) {
    if (nextDepth === "Deep" && depth !== "Deep") {
      setDiveActive(true);
      window.setTimeout(() => setDiveActive(false), 1300);
    }
    setDepth(nextDepth);
    saveDepth(nextDepth);
  }

  const deep = depth === "Deep";
  const modeOptions: Array<{
    mode: CompanionMode;
    label: string;
    hint: string;
    meter: string;
  }> = [
    {
      mode: "Shallow",
      label: "Light check-in",
      hint: "Stay near the surface and choose one manageable next step.",
      meter: "20m"
    },
    {
      mode: "Deep",
      label: "Pattern exploration",
      hint: "Look beneath the event and notice what may be repeating.",
      meter: "100m"
    }
  ];

  return (
    <main className="relative min-h-screen overflow-hidden">
      <OceanScene tone={deep ? "deep" : "shallow"} />
      <DiveTransition active={diveActive} />
      <DemoStatusPanel mode={depth} variant={deep ? "dark" : "light"} />
      <Link className={cx("fixed left-5 top-5 z-10 rounded-full border px-4 py-2 text-sm font-semibold shadow-soft backdrop-blur transition", deep ? "border-sky-100/40 bg-[#061a2d]/78 text-white hover:bg-[#08263e]" : "border-white/58 bg-white/46 text-ink/62 hover:bg-white/70")} href="/">
        {deep ? "TDG Wellbeing Mirror · Deep" : "TDG Wellbeing Mirror"}
      </Link>

      <section className="mx-auto flex min-h-screen max-w-4xl flex-col justify-center px-5 py-16">
        <div className="mx-auto mb-6 max-w-2xl text-center">
          <p className={deep ? "text-sm font-semibold text-sky-100/70" : "text-sm font-semibold text-reef"}>
            Continue from your latest reflection
          </p>
          <h1 className={deep ? "mt-3 text-balance text-4xl font-semibold leading-tight text-white md:text-6xl" : "mt-3 text-balance text-4xl font-semibold leading-tight text-ink md:text-6xl"}>
            Companion
          </h1>
        </div>

        <MirrorPanel className="mx-auto w-full max-w-3xl" clarity={deep ? 0.62 : 0.82} tone={deep ? "deep" : "light"}>
          <div className="mb-4 grid gap-2 sm:grid-cols-2">
            {modeOptions.map((option) => {
              const selected = option.mode === depth;
              return (
                <button
                  className={cx(
                    "rounded-[1.2rem] border p-4 text-left transition hover:-translate-y-0.5",
                    deep
                      ? selected
                        ? "border-cyan-100/34 bg-cyan-100/14 text-white"
                        : "border-sky-100/14 bg-white/6 text-sky-50/60 hover:bg-white/10"
                      : selected
                        ? "border-reef/24 bg-white/78 text-ink shadow-soft"
                        : "border-white/54 bg-white/36 text-ink/54 hover:bg-white/58"
                  )}
                  key={option.mode}
                  onClick={() => chooseDepth(option.mode)}
                  type="button"
                >
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-sm font-semibold">{option.label}</span>
                    <span
                      className={cx(
                        "rounded-full border px-2 py-0.5 text-[0.68rem] font-semibold",
                        deep ? "border-current/20 text-current/70" : "border-current/18 text-current/60"
                      )}
                    >
                      {option.mode === "Deep" ? "Deep" : "Light"}
                    </span>
                  </div>
                  <p className={cx("mt-2 text-xs leading-5", deep ? "text-sky-50/58" : "text-ink/48")}>
                    {option.hint}
                  </p>
                </button>
              );
            })}
          </div>

          <CompanionChat key={depth} mode={depth} />
        </MirrorPanel>
      </section>
    </main>
  );
}
