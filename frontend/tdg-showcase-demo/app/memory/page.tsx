"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Button } from "@/components/Button";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { LogoutLink } from "@/components/LogoutLink";
import { MemoryVisuals } from "@/components/MemoryVisuals";
import { OceanScene } from "@/components/OceanScene";
import { nextReflection, patternFragments, patternSentence } from "@/data/demoPatterns";
import { PatternMemory, fetchPatternMemory } from "@/lib/api-client";

const fallbackMemory: PatternMemory = {
  source: "demo-fallback",
  savedReflectionsCount: 0,
  repeatedTriggers: patternFragments.map((item) => item.label).slice(0, 2),
  possibleEmotionalThemes: ["quiet pressure"],
  possibleCognitiveThemes: ["responsibility becoming personal"],
  possibleBehavioralThemes: ["replaying conversations afterward"],
  possibleGrowthDirection: nextReflection,
  summaryText: patternSentence,
  lastUpdated: "",
  trajectory: [
    { label: "Session 1", timestamp: "", cue: "group responsibility" },
    { label: "Session 2", timestamp: "", cue: "quiet pressure" },
    { label: "Session 3", timestamp: "", cue: "replaying afterward" }
  ]
};

export default function MemoryPage() {
  const [memory, setMemory] = useState<PatternMemory>(fallbackMemory);
  const [sourceLabel, setSourceLabel] = useState("Loading local backend...");

  useEffect(() => {
    let active = true;

    async function loadMemory() {
      try {
        const result = await fetchPatternMemory();
        if (!active) return;
        setMemory(result);
        setSourceLabel("Local backend pattern memory");
      } catch {
        if (!active) return;
        setMemory(fallbackMemory);
        setSourceLabel("Demo fallback: backend unavailable");
      }
    }

    loadMemory();
    return () => {
      active = false;
    };
  }, []);

  return (
    <main className="relative min-h-screen overflow-hidden">
      <OceanScene tone="deep" />
      <DemoStatusPanel mode="Deep" variant="dark" />
      <Link className="fixed left-5 top-5 z-10 rounded-full border border-sky-100/18 bg-white/8 px-4 py-2 text-sm font-semibold text-sky-50/72 shadow-soft backdrop-blur transition hover:bg-white/12" href="/experience">
        Back to modes
      </Link>
      <LogoutLink className="fixed right-5 top-16 z-30" />
      <section className="mx-auto flex min-h-screen max-w-6xl flex-col justify-center px-5 py-16">
        <div className="mx-auto max-w-2xl text-center">
          <p className="text-sm font-semibold text-sky-100/70">Memory</p>
          <h1 className="mt-3 text-balance text-4xl font-semibold leading-tight text-white md:text-6xl">
            Patterns over time.
          </h1>
          <p className="mt-4 text-base leading-7 text-sky-50/62">A quiet view of what keeps returning.</p>
        </div>
        <MemoryVisuals memory={memory} />
        <details className="mx-auto mt-4 w-full max-w-5xl rounded-[1.2rem] border border-sky-100/12 bg-white/6 px-4 py-3 text-sm text-sky-50/52 backdrop-blur">
          <summary className="cursor-pointer font-semibold text-sky-50/62">Demo details</summary>
          <p className="mt-2">{sourceLabel}</p>
          <p className="mt-1">{memory.summaryText}</p>
        </details>
        <div className="mt-7 flex justify-center">
          <Button href="/companion" variant="secondary">Return to Companion</Button>
        </div>
      </section>
    </main>
  );
}
