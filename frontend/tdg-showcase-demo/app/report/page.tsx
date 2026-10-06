"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, RotateCcw } from "lucide-react";
import { Button } from "@/components/Button";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { LogoutLink } from "@/components/LogoutLink";
import { MirrorPanel } from "@/components/MirrorPanel";
import { OceanScene } from "@/components/OceanScene";
import { ReportVisuals } from "@/components/ReportVisuals";
import { MirrorReport, fallbackReport } from "@/data/demoReport";
import { BackendReport, BackendSession, fetchLatestConversationReport, fetchLatestSession } from "@/lib/api-client";
import { loadReport } from "@/lib/demo-state";

export default function ReportPage() {
  const [isLoading, setIsLoading] = useState(true);
  const [report, setReport] = useState<MirrorReport>(fallbackReport);
  const [sourceLabel, setSourceLabel] = useState("Loading local backend...");
  const [session, setSession] = useState<BackendSession | null>(null);
  const [conversationReport, setConversationReport] = useState<BackendReport | null>(null);

  useEffect(() => {
    let active = true;

    const reportKind = window.sessionStorage.getItem("tdg-last-report-kind");
    const storedConversationReport = reportKind === "assessment"
      ? null
      : window.sessionStorage.getItem("tdg-conversation-report");
    if (storedConversationReport) {
      try {
        setConversationReport(JSON.parse(storedConversationReport) as BackendReport);
        setSourceLabel("Conversation report");
        setIsLoading(false);
        return () => {
          active = false;
        };
      } catch {
        window.sessionStorage.removeItem("tdg-conversation-report");
      }
    }

    async function loadLatestReport() {
      try {
        if (reportKind === "assessment") {
          const result = await fetchLatestSession();
          if (!active) return;

          if (result.session?.assessmentReport) {
            setConversationReport(result.session.assessmentReport);
            setSourceLabel("Local backend assessment report");
          } else {
            setReport(loadReport());
            setSession(null);
            setSourceLabel("Demo fallback: no backend session yet");
          }
          setIsLoading(false);
          return;
        }

        const conversationResult = await fetchLatestConversationReport();
        if (conversationResult.report) {
          setConversationReport(conversationResult.report as BackendReport);
          setSourceLabel("Conversation report");
          setIsLoading(false);
          return;
        }

        const result = await fetchLatestSession();
        if (!active) return;

        if (result.session?.assessmentReport) {
          setConversationReport(result.session.assessmentReport);
          setSourceLabel("Local backend report");
        } else {
          setReport(loadReport());
          setSession(null);
          setSourceLabel("Demo fallback: no backend session yet");
        }
        setIsLoading(false);
      } catch {
        if (!active) return;
        setReport(loadReport());
        setSession(null);
        setSourceLabel("Demo fallback: backend unavailable");
        setIsLoading(false);
      }
    }

    loadLatestReport();
    return () => {
      active = false;
    };
  }, []);

  if (isLoading) {
    return (
      <main className="relative flex min-h-screen items-center justify-center overflow-hidden">
        <OceanScene tone="report" />
        <DemoStatusPanel />
        <p aria-live="polite" className="relative z-10 text-sm font-semibold text-ink/65" role="status">
          Preparing your reflection report...
        </p>
      </main>
    );
  }

  if (conversationReport) {
    return <ConversationReportPage report={conversationReport} />;
  }

  return (
    <main className="relative min-h-screen overflow-hidden">
      <OceanScene tone="report" />
      <DemoStatusPanel mode={report.suggestedDepth} />
      <Link className="fixed left-5 top-5 z-10 rounded-full border border-white/58 bg-white/46 px-4 py-2 text-sm font-semibold text-ink/62 shadow-soft backdrop-blur transition hover:bg-white/70" href="/experience">
        Back to modes
      </Link>
      <LogoutLink className="fixed right-5 top-16 z-30" />

      <section className="mx-auto flex min-h-screen max-w-5xl items-center px-5 py-16">
        <MirrorPanel className="w-full" emerging>
          <p className="text-sm font-semibold text-reef">Mirror report</p>
          <h1 className="mt-3 text-balance text-4xl font-semibold leading-tight text-ink md:text-6xl">
            Something has surfaced.
          </h1>
          <p className="mt-4 max-w-2xl text-base leading-7 text-ink/58">
            A visual mirror of what your reflection brought forward.
          </p>

          <ReportVisuals report={report} />

          <details className="mt-5 rounded-[1.2rem] border border-white/46 bg-white/28 px-4 py-3 text-sm text-ink/56">
            <summary className="cursor-pointer font-semibold text-ink/58">Demo details</summary>
            <div className="mt-4 grid gap-3 md:grid-cols-4">
              <MetaItem label="Source" value={sourceLabel} />
              <MetaItem label="Session id" value={session?.id || "Not saved"} />
              <MetaItem label="Timestamp" value={formatTimestamp(session?.timestamp)} />
              <MetaItem
                label="Safety status"
                value={session?.safetyStatus?.isRisk ? "Paused" : session ? "Clear" : "Fallback"}
              />
            </div>
            <p className="mt-4 text-xs leading-5 text-ink/45">{report.uncertainty}</p>
          </details>

          <div className="mt-7 flex flex-col gap-3 sm:flex-row">
            <Button href="/companion">
              Continue with Companion <ArrowRight aria-hidden="true" className="h-4 w-4" />
            </Button>
            <Button href="/assessment" variant="ghost">
              <RotateCcw aria-hidden="true" className="h-4 w-4" /> Start again
            </Button>
          </div>
        </MirrorPanel>
      </section>
    </main>
  );
}

function ConversationReportPage({ report }: { report: BackendReport }) {
  return (
    <main className="relative min-h-screen overflow-hidden">
      <OceanScene tone="report" />
      <DemoStatusPanel />
      <Link className="fixed left-5 top-5 z-10 rounded-full border border-white/58 bg-white/46 px-4 py-2 text-sm font-semibold text-ink/62 shadow-soft backdrop-blur transition hover:bg-white/70" href="/experience">
        Back to modes
      </Link>
      <LogoutLink className="fixed right-5 top-16 z-30" />
      <section className="mx-auto flex min-h-screen max-w-5xl items-center px-5 py-16">
        <MirrorPanel className="w-full" emerging>
          <p className="text-sm font-semibold text-reef">Reflection report</p>
          <h1 className="mt-3 text-balance text-4xl font-semibold leading-tight text-ink md:text-6xl">
            What your reflection brought forward
          </h1>
          <p className="mt-5 max-w-3xl text-lg leading-8 text-ink/66">{report.overall_summary}</p>

          <ReportList title="Strengths you described" items={report.personal_resources} />
          <ReportList title="Worth noticing" items={report.areas_worth_noticing} />
          <ReportList title="Possible next steps" items={report.optional_next_steps} />

          {report.well_being_profile && report.well_being_profile.length > 0 && (
            <section className="mt-7">
              <h2 className="text-2xl font-semibold text-ink">Your reflection profile</h2>
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                {report.well_being_profile.map((item) => (
                  <article className="rounded-[1.2rem] border border-white/58 bg-white/48 p-4" key={item.dimension}>
                    <div className="flex items-center justify-between gap-3">
                      <h3 className="font-semibold capitalize text-ink">{item.dimension}</h3>
                      <span className="rounded-full bg-reef/10 px-2.5 py-1 text-xs font-semibold capitalize text-reef">{item.status}</span>
                    </div>
                    <p className="mt-3 text-sm leading-6 text-ink/66">{item.summary}</p>
                    <p className="mt-3 text-sm font-semibold leading-6 text-reef/80">{item.reflection_question}</p>
                  </article>
                ))}
              </div>
            </section>
          )}

          <ReportList title="Questions to carry forward" items={report.reflection_questions} />
          <ReportList title="Limitations" items={report.limitations} />
        </MirrorPanel>
      </section>
    </main>
  );
}

function ReportList({ title, items }: { title: string; items?: string[] }) {
  if (!items || items.length === 0) return null;
  return (
    <section className="mt-7">
      <h2 className="text-2xl font-semibold text-ink">{title}</h2>
      <ul className="mt-3 grid gap-2">
        {items.map((item, index) => (
          <li className="rounded-[1.1rem] border border-white/58 bg-white/48 p-4 text-sm leading-6 text-ink/68" key={`${title}-${index}`}>
            {item}
          </li>
        ))}
      </ul>
    </section>
  );
}

function MetaItem({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-[0.68rem] font-semibold uppercase tracking-normal text-ink/42">{label}</p>
      <p className="mt-1 break-words text-sm font-semibold text-ink/66">{value}</p>
    </div>
  );
}

function formatTimestamp(timestamp?: string) {
  if (!timestamp) return "Not available";
  return timestamp.replace("T", " ");
}
