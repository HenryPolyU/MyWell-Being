"use client";

import { CalendarDays, Compass, Layers3 } from "lucide-react";
import { PatternMemory } from "@/lib/api-client";
import { cx } from "@/lib/utils";

export function MemoryVisuals({ memory }: { memory: PatternMemory }) {
  const timeline = normalizedTimeline(memory);
  const trendSteps = memory.trendSteps?.length ? memory.trendSteps : fallbackTrendSteps;
  const comparison = memory.comparisonSummary || {};
  const themeCount = [
    ...memory.repeatedTriggers,
    ...memory.possibleEmotionalThemes,
    ...memory.possibleCognitiveThemes,
    ...memory.possibleBehavioralThemes
  ].filter(Boolean).length;

  return (
    <section className="mx-auto mt-8 w-full max-w-5xl rounded-[2rem] border border-sky-100/16 bg-white/8 p-5 text-sky-50 shadow-[0_28px_90px_rgba(0,10,24,0.24)] backdrop-blur-2xl md:p-7">
      <div className="grid gap-4 lg:grid-cols-[0.8fr_1.2fr] lg:items-start">
        <div>
          <p className="text-sm font-semibold text-cyan-100/76">Your mirror becomes clearer over time.</p>
          <h2 className="mt-3 text-balance text-3xl font-semibold leading-tight text-white md:text-5xl">
            {memory.savedReflectionsCount || "New"} saved reflections.
          </h2>
          <div className="mt-6 grid grid-cols-3 gap-2">
            <Stat icon={CalendarDays} label="Sessions" value={String(memory.savedReflectionsCount)} />
            <Stat icon={Layers3} label="Chats" value={String(memory.companionConversationCount || 0)} />
            <Stat icon={Compass} label="Themes" value={String(themeCount)} />
          </div>
          <div className="mt-5 rounded-[1.2rem] border border-cyan-100/14 bg-cyan-100/8 p-4">
            <p className="text-xs font-semibold uppercase tracking-normal text-cyan-100/60">Most repeated theme</p>
            <p className="mt-2 text-lg font-semibold text-white">{memory.mostRepeatedTheme || "early reflection"}</p>
            <p className="mt-2 text-sm leading-6 text-sky-50/58">
              {memory.currentGrowthDirection || memory.possibleGrowthDirection}
            </p>
          </div>
        </div>

        <div className="space-y-5">
          <div className="rounded-[1.4rem] border border-sky-100/14 bg-sky-950/18 p-4">
            <p className="text-xs font-semibold uppercase tracking-normal text-sky-100/54">Reflection timeline</p>
            <div className="mt-5 grid gap-3 md:grid-cols-4">
              {timeline.map((point, index) => (
                <div className="relative" key={`${point.label}-${index}`}>
                  {index < timeline.length - 1 && (
                    <span className="absolute left-[calc(50%+1.4rem)] top-5 hidden h-px w-[calc(100%-2.8rem)] bg-cyan-100/24 md:block" />
                  )}
                  <div className="flex flex-col items-center text-center">
                    <span className="flex h-10 w-10 items-center justify-center rounded-full border border-cyan-100/28 bg-cyan-100/12 text-sm font-semibold text-white">
                      {index + 1}
                    </span>
                    <p className="mt-3 text-sm font-semibold text-white">{point.label}</p>
                    <p className="mt-1 text-[0.68rem] font-semibold uppercase tracking-normal text-cyan-100/48">{point.type}</p>
                    <p className="mt-1 line-clamp-2 text-xs leading-5 text-sky-50/56">{point.theme}</p>
                    <span className="mt-2 rounded-full border border-sky-100/14 px-2 py-0.5 text-[0.68rem] font-semibold text-sky-50/46">
                      {point.change}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-[1.4rem] border border-sky-100/14 bg-sky-950/18 p-4">
            <p className="text-xs font-semibold uppercase tracking-normal text-sky-100/54">Pattern tracker</p>
            <div className="mt-4 grid gap-3">
              <PatternBar label="Feeling" items={memory.possibleEmotionalThemes} index={0} />
              <PatternBar label="Thinking" items={memory.possibleCognitiveThemes} index={1} />
              <PatternBar label="Response" items={memory.possibleBehavioralThemes} index={2} />
              <PatternBar label="Coping" items={memory.repeatedTriggers} index={3} />
            </div>
            <div className="mt-5 grid gap-3 sm:grid-cols-4">
              {trendSteps.map((step) => (
                <div
                  className={cx(
                    "rounded-full border px-3 py-2 text-center text-xs font-semibold",
                    step.state === "active"
                      ? "border-cyan-100/24 bg-cyan-100/12 text-white"
                      : "border-sky-100/12 bg-white/6 text-sky-50/42"
                  )}
                  key={step.label}
                >
                  {step.label}
                </div>
              ))}
            </div>
            <details className="mt-5 rounded-[1rem] border border-sky-100/12 bg-white/6 px-4 py-3 text-sm text-sky-50/58">
              <summary className="cursor-pointer font-semibold text-sky-50/66">Compared with earlier reflections</summary>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                <CompareItem label="Earlier" value={comparison.earlier || "early reflection"} />
                <CompareItem label="Today" value={comparison.today || "new observation"} />
                <CompareItem label="Repeated response" value={comparison.repeatedResponse || "still forming"} />
                <CompareItem label="Possible shift" value={comparison.possibleShift || "more self-observation"} />
              </div>
            </details>
          </div>
        </div>
      </div>
    </section>
  );
}

function Stat({
  icon: Icon,
  label,
  value
}: {
  icon: typeof CalendarDays;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-[1rem] border border-sky-100/14 bg-white/8 p-3">
      <Icon aria-hidden="true" className="h-4 w-4 text-cyan-100/66" />
      <p className="mt-3 text-2xl font-semibold text-white">{value}</p>
      <p className="mt-1 text-[0.68rem] font-semibold uppercase tracking-normal text-sky-50/44">{label}</p>
    </div>
  );
}

function PatternBar({ label, items, index }: { label: string; items: string[]; index: number }) {
  const count = items.filter(Boolean).length;
  const width = Math.max(22, Math.min(100, count * 30));

  return (
    <div className="grid gap-2 sm:grid-cols-[5rem_1fr] sm:items-center">
      <p className="text-sm font-semibold text-white">{label}</p>
      <div>
        <div className="h-2 overflow-hidden rounded-full bg-sky-950/72">
          <div
            className={cx(
              "h-full rounded-full",
              index === 0 && "bg-cyan-200/78",
              index === 1 && "bg-sky-300/78",
              index === 2 && "bg-emerald-200/70",
              index === 3 && "bg-amber-200/68"
            )}
            style={{ width: `${width}%` }}
          />
        </div>
        <p className="mt-1 line-clamp-1 text-xs text-sky-50/48">
          {(items.length ? items : ["waiting for more reflections"]).slice(0, 2).join(" · ")}
        </p>
      </div>
    </div>
  );
}

function CompareItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[0.9rem] border border-sky-100/10 bg-sky-950/16 p-3">
      <p className="text-[0.68rem] font-semibold uppercase tracking-normal text-sky-100/46">{label}</p>
      <p className="mt-1 text-sm leading-5 text-sky-50/72">{value}</p>
    </div>
  );
}

const fallbackTrendSteps = [
  { label: "Noticed event", state: "active" },
  { label: "Named feeling", state: "active" },
  { label: "Saw pattern", state: "next" },
  { label: "Chose next step", state: "next" }
];

function normalizedTimeline(memory: PatternMemory) {
  if (memory.timeline?.length) return memory.timeline.slice(0, 4);

  const fallback = [
    { label: "Session 1", timestamp: "", type: "assessment", theme: "first reflection", tag: "new", change: "new pattern" },
    { label: "Session 2", timestamp: "", type: "companion", theme: "theme repeats", tag: "repeat", change: "reinforced" },
    { label: "Session 3", timestamp: "", type: "assessment", theme: "pattern appears", tag: "pattern", change: "reinforced" },
    { label: "Today", timestamp: "", type: "current", theme: "next observation", tag: "growth", change: "next step" }
  ];

  return fallback;
}
