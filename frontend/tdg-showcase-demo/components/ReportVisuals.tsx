"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  Brain,
  Compass,
  Eye,
  FileText,
  HelpCircle,
  MessageCircle,
  Mic,
  Route,
  Sparkles,
  Video,
  X
} from "lucide-react";
import { Button } from "@/components/Button";
import { MirrorReport } from "@/data/demoReport";
import { cx } from "@/lib/utils";

type DetailKey =
  | "feeling"
  | "thinking"
  | "response"
  | "coping"
  | "observed"
  | "question"
  | "companion";

export function ReportVisuals({ report }: { report: MirrorReport }) {
  const [detail, setDetail] = useState<DetailKey | null>(null);
  const details = getDetails(report);

  return (
    <div className="mt-8 space-y-5">
      <section className="relative overflow-hidden rounded-[2rem] border border-white/58 bg-white/44 p-5 md:p-7">
        <div className="pointer-events-none absolute -right-24 -top-28 h-72 w-72 rounded-full bg-tide/16 blur-3xl" />
        <div className="grid gap-6 lg:grid-cols-[19rem_1fr] lg:items-center">
          <MirrorOrb active={detail} onSelect={setDetail} />
          <div className="relative">
            <p className="text-xs font-semibold uppercase tracking-normal text-reef">What surfaced</p>
            <h2 className="mt-3 text-balance text-3xl font-semibold leading-tight text-ink md:text-5xl">
              {report.suggestedDepth === "Deep" ? "A repeating thread may be visible." : "A small next step may be enough."}
            </h2>
            <p className="mt-4 max-w-xl text-base leading-7 text-ink/58">{report.summary}</p>
            <div className="mt-6 flex flex-wrap gap-2">
              {(["feeling", "thinking", "response", "coping"] as DetailKey[]).map((key) => (
                <button
                  className={cx(
                    "rounded-full border px-3.5 py-2 text-sm font-semibold transition hover:-translate-y-0.5",
                    detail === key ? "border-reef/28 bg-reef/12 text-reef" : "border-white/58 bg-white/48 text-ink/58"
                  )}
                  key={key}
                  onClick={() => setDetail(key)}
                  type="button"
                >
                  {details[key].title}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-[0.9fr_1.1fr]">
        <MultimodalStatus onSelect={setDetail} selected={detail} />
        <EvidenceChain onSelect={setDetail} selected={detail} />
      </div>

      <AnimatePresence>
        {detail && (
          <motion.section
            animate={{ opacity: 1, y: 0 }}
            className="rounded-[1.6rem] border border-white/60 bg-white/70 p-5 text-ink shadow-[0_24px_80px_rgba(17,67,83,0.14)] backdrop-blur-2xl"
            exit={{ opacity: 0, y: 12 }}
            initial={{ opacity: 0, y: 14 }}
            transition={{ duration: 0.22 }}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-normal text-reef">Detail</p>
                <h3 className="mt-2 text-2xl font-semibold text-ink">{details[detail].title}</h3>
              </div>
              <button
                className="flex h-9 w-9 items-center justify-center rounded-full border border-white/60 bg-white/58 text-ink/46 transition hover:text-ink"
                onClick={() => setDetail(null)}
                type="button"
              >
                <X aria-hidden="true" className="h-4 w-4" />
                <span className="sr-only">Close detail</span>
              </button>
            </div>
            <div className="mt-5 grid gap-3 md:grid-cols-3">
              <DetailItem label="What this means" value={details[detail].meaning} />
              <DetailItem label="Evidence" value={details[detail].evidence} />
              <DetailItem label="Why possible" value="This is a reflection prompt, not a conclusion." />
            </div>
            <div className="mt-4 rounded-[1.1rem] border border-reef/16 bg-reef/8 p-4">
              <p className="text-xs font-semibold uppercase tracking-normal text-reef">Question</p>
              <p className="mt-2 text-base leading-7 text-ink/72">{details[detail].question}</p>
            </div>
            <Button className="mt-5" href="/companion">
              Continue in Companion <ArrowRight aria-hidden="true" className="h-4 w-4" />
            </Button>
          </motion.section>
        )}
      </AnimatePresence>
    </div>
  );
}

function MirrorOrb({
  active,
  onSelect
}: {
  active: DetailKey | null;
  onSelect: (detail: DetailKey) => void;
}) {
  const items: Array<{ key: DetailKey; label: string; icon: typeof Sparkles; position: string }> = [
    { key: "feeling", label: "Feeling", icon: Sparkles, position: "left-1/2 top-2 -translate-x-1/2" },
    { key: "thinking", label: "Thinking", icon: Brain, position: "right-2 top-1/2 -translate-y-1/2" },
    { key: "response", label: "Response", icon: Route, position: "bottom-2 left-1/2 -translate-x-1/2" },
    { key: "coping", label: "Coping path", icon: Compass, position: "left-2 top-1/2 -translate-y-1/2" }
  ];

  return (
    <div className="relative mx-auto h-72 w-72">
      <svg aria-hidden="true" className="absolute inset-0 h-full w-full" viewBox="0 0 288 288">
        <circle cx="144" cy="144" fill="rgba(39,143,153,0.08)" r="116" stroke="rgba(39,143,153,0.18)" strokeWidth="2" />
        <circle cx="144" cy="144" fill="rgba(255,255,255,0.52)" r="78" stroke="rgba(39,143,153,0.22)" strokeWidth="2" />
        <circle cx="144" cy="144" fill="rgba(255,255,255,0.82)" r="38" stroke="rgba(39,143,153,0.32)" strokeWidth="2" />
        <path d="M144 28 L144 260 M28 144 L260 144 M62 62 L226 226 M226 62 L62 226" stroke="rgba(23,49,63,0.09)" strokeWidth="2" />
        <path d="M144 28 C214 46 249 84 260 144 C244 211 204 251 144 260 C78 245 40 207 28 144 C44 82 82 44 144 28Z" fill="none" stroke="rgba(92,198,201,0.42)" strokeWidth="8" />
        <text fill="#17313f" fontSize="16" fontWeight="700" textAnchor="middle" x="144" y="149">
          mirror
        </text>
      </svg>
      {items.map((item) => {
        const Icon = item.icon;
        return (
          <button
            className={cx(
              "absolute flex min-w-[7.8rem] items-center gap-2 rounded-full border px-3 py-2 text-xs font-semibold shadow-soft transition hover:-translate-y-0.5",
              item.position,
              active === item.key ? "border-reef/30 bg-reef text-white" : "border-white/62 bg-white/78 text-ink"
            )}
            key={item.key}
            onClick={() => onSelect(item.key)}
            type="button"
          >
            <Icon aria-hidden="true" className={cx("h-3.5 w-3.5", active === item.key ? "text-white" : "text-reef")} />
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

function MultimodalStatus({
  onSelect,
  selected
}: {
  onSelect: (detail: DetailKey) => void;
  selected: DetailKey | null;
}) {
  const nodes = [
    { label: "Text", status: "Active", icon: FileText, active: true },
    { label: "Voice", status: "Future", icon: Mic, active: false },
    { label: "Video", status: "Future", icon: Video, active: false }
  ];

  return (
    <section className="rounded-[1.6rem] border border-white/58 bg-white/42 p-5">
      <p className="text-xs font-semibold uppercase tracking-normal text-reef">Input status</p>
      <div className="mt-5 grid grid-cols-3 gap-2">
        {nodes.map((node) => {
          const Icon = node.icon;
          return (
            <div
              className={cx(
                "rounded-[1.1rem] border px-3 py-4 text-center",
                node.active ? "border-reef/24 bg-reef/10" : "border-white/58 bg-white/44"
              )}
              key={node.label}
            >
              <Icon aria-hidden="true" className={cx("mx-auto h-5 w-5", node.active ? "text-reef" : "text-ink/34")} />
              <p className="mt-3 text-sm font-semibold text-ink">{node.label}</p>
              <p className={cx("mt-1 text-xs font-semibold", node.active ? "text-reef" : "text-ink/38")}>{node.status}</p>
            </div>
          );
        })}
      </div>
      <button
        className={cx(
          "mt-5 flex w-full items-center justify-between rounded-full border px-4 py-3 text-sm font-semibold transition hover:-translate-y-0.5",
          selected === "observed" ? "border-reef/26 bg-reef/10 text-reef" : "border-white/58 bg-white/46 text-ink/64"
        )}
        onClick={() => onSelect("observed")}
        type="button"
      >
        Observed cues
        <ArrowRight aria-hidden="true" className="h-4 w-4" />
      </button>
    </section>
  );
}

function EvidenceChain({
  onSelect,
  selected
}: {
  onSelect: (detail: DetailKey) => void;
  selected: DetailKey | null;
}) {
  const chain: Array<{ key: DetailKey; label: string; icon: typeof Eye }> = [
    { key: "observed", label: "Cue", icon: Eye },
    { key: "thinking", label: "Pattern", icon: Brain },
    { key: "question", label: "Question", icon: HelpCircle },
    { key: "companion", label: "Companion", icon: MessageCircle }
  ];

  return (
    <section className="rounded-[1.6rem] border border-white/58 bg-white/42 p-5">
      <p className="text-xs font-semibold uppercase tracking-normal text-reef">What to explore next</p>
      <div className="mt-5 grid gap-3 sm:grid-cols-4">
        {chain.map((item, index) => {
          const Icon = item.icon;
          return (
            <div className="relative" key={item.key}>
              {index < chain.length - 1 && (
                <ArrowRight aria-hidden="true" className="absolute -right-3 top-9 z-10 hidden h-4 w-4 text-reef/48 sm:block" />
              )}
              <button
                className={cx(
                  "h-full w-full rounded-[1.05rem] border p-3 text-left transition hover:-translate-y-0.5",
                  selected === item.key ? "border-reef/26 bg-reef/10 text-reef" : "border-white/58 bg-white/46 text-ink"
                )}
                onClick={() => onSelect(item.key)}
                type="button"
              >
                <Icon aria-hidden="true" className="h-4 w-4 text-reef" />
                <p className="mt-3 text-sm font-semibold">{item.label}</p>
              </button>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function DetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[1rem] border border-white/58 bg-white/48 p-3">
      <p className="text-xs font-semibold uppercase tracking-normal text-ink/42">{label}</p>
      <p className="mt-2 text-sm leading-6 text-ink/66">{value}</p>
    </div>
  );
}

function getDetails(report: MirrorReport): Record<DetailKey, { title: string; meaning: string; evidence: string; question: string }> {
  const cue = first(report.observableCues, "your written reflection");
  const question = first(report.reflectionQuestions, "What feels worth exploring next?");
  return {
    feeling: {
      title: "Feeling",
      meaning: first(report.possibleEmotionalPatterns, "A feeling pattern may be emerging."),
      evidence: cue,
      question
    },
    thinking: {
      title: "Thinking",
      meaning: first(report.possibleCognitivePatterns, "A meaning pattern may be emerging."),
      evidence: report.heard,
      question
    },
    response: {
      title: "Response",
      meaning: first(report.possibleBehavioralPatterns, "A response pattern may be emerging."),
      evidence: cue,
      question
    },
    coping: {
      title: "Coping path",
      meaning: report.nextStep,
      evidence: report.summary,
      question
    },
    observed: {
      title: "Observed cues",
      meaning: (report.observableCues || []).slice(0, 3).join(", ") || "Text reflection was reviewed.",
      evidence: report.perceptionSummary || cue,
      question
    },
    question: {
      title: "Reflection question",
      meaning: question,
      evidence: "Chosen from the possible patterns in this report.",
      question
    },
    companion: {
      title: "Companion topic",
      meaning: report.suggestedDepth === "Deep" ? "Continue with a deeper reflection." : "Continue with a light check-in.",
      evidence: report.summary,
      question
    }
  };
}

function first(items: string[] | undefined, fallback: string) {
  return items?.find(Boolean) || fallback;
}
