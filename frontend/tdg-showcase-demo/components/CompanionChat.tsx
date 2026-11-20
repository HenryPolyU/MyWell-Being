"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { FileText, LoaderCircle, Mic, Send, Sparkles, Square, X } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ChatMessage,
  CompanionMode
} from "@/data/demoCompanion";
import {
  CompanionSessionReport,
  finishConversation,
  sendCompanionMessage,
  startConversation
} from "@/lib/api-client";
import { positiveCompanionSample } from "@/data/companionSample";
import { useSampleAccess } from "@/lib/useSampleAccess";
import { cx } from "@/lib/utils";

const retrievalTestSamples = [
  {
    label: "Counselling sample",
    message: "我在港理工讀書，最近壓力很大。學校有什麼心理輔導支援？要怎麼預約？"
  },
  {
    label: "Coffee sample",
    message: "推薦喝咖啡的地方"
  },
  {
    label: "Search campus events",
    message: "請搜尋港理工本週有哪些校園活動，列出活動名稱、日期及官方來源連結。"
  }
];
type InputMode = "text" | "voice";

export function CompanionChat({ mode }: { mode: CompanionMode }) {
  const router = useRouter();
  const canUseSamples = useSampleAccess();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [inputMode, setInputMode] = useState<InputMode>("text");
  const [recording, setRecording] = useState(false);
  const [voiceCaptured, setVoiceCaptured] = useState(false);
  const [fallbackNotice, setFallbackNotice] = useState("");
  const [sessionReport, setSessionReport] = useState<CompanionSessionReport | null>(null);
  const [reportOpen, setReportOpen] = useState(false);
  const [reportLoading, setReportLoading] = useState(false);
  const [sampleLoading, setSampleLoading] = useState(false);
  const [sampleIndex, setSampleIndex] = useState(0);
  const [conversationFinished, setConversationFinished] = useState(false);
  const messagesViewportRef = useRef<HTMLDivElement>(null);
  const reportLoadingRef = useRef<HTMLElement>(null);
  const startRequestRef = useRef<{
    mode: CompanionMode;
    promise: ReturnType<typeof startConversation>;
  } | null>(null);

  useEffect(() => {
    let active = true;
    if (!startRequestRef.current || startRequestRef.current.mode !== mode) {
      startRequestRef.current = { mode, promise: startConversation(mode) };
    }
    const startRequest = startRequestRef.current.promise;
    setMessages([]);
    setSessionId("");
    setDraft("");
    setSampleIndex(0);
    setConversationFinished(false);
    setFallbackNotice("Connecting to conversation backend...");
    startRequest
      .then((result) => {
        if (!active) return;
        setSessionId(result.session_id);
        if (result.reply) {
          setMessages([{ role: "companion", content: result.reply, meta: { source: "backend", mode } }]);
        }
        setFallbackNotice("");
      })
      .catch(() => {
        if (active) setFallbackNotice("Conversation backend unavailable");
      });
    return () => {
      active = false;
    };
  }, [mode]);
  useEffect(() => {
    const viewport = messagesViewportRef.current;
    if (viewport) {
      viewport.scrollTo({ top: viewport.scrollHeight, behavior: "smooth" });
    }
  }, [messages, sending]);
  useEffect(() => {
    if (reportLoading) {
      reportLoadingRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [reportLoading]);

  async function send(content: string, promptIntent?: string) {
    const trimmed = content.trim();
    if (!trimmed || sending || !sessionId || conversationFinished) return;
    setSending(true);
    setMessages((current) => [...current, { role: "user", content: trimmed }]);
    setDraft("");

    try {
      const result = await sendCompanionMessage(sessionId, trimmed, mode, promptIntent);
      setFallbackNotice("");
      setMessages((current) => [
        ...current,
        {
          role: "companion",
          content: result.reply,
          meta: {
            source: "backend",
            mode,
            workflowStep: result.workflow_step,
            citations: result.citations
          }
        }
      ]);
    } catch (error) {
      setFallbackNotice(error instanceof Error ? error.message : "Message could not be sent. Please try again.");
    } finally {
      setSending(false);
    }
  }

  async function loadSampleConversation() {
    if (!sessionId || sending || sampleLoading || conversationFinished || sampleIndex >= positiveCompanionSample.length) return;
    const sampleMessage = positiveCompanionSample[sampleIndex];
    setSampleLoading(true);
    setFallbackNotice(`Loading sample ${sampleIndex + 1} of ${positiveCompanionSample.length}...`);
    try {
      setMessages((current) => [...current, { role: "user", content: sampleMessage }]);
      const result = await sendCompanionMessage(sessionId, sampleMessage, mode, "sample_reflection");
      setMessages((current) => [
        ...current,
        {
          role: "companion",
          content: result.reply,
          meta: {
            source: "backend",
            mode,
            workflowStep: result.workflow_step,
            citations: result.citations
          }
        }
      ]);
      const nextIndex = sampleIndex + 1;
      setSampleIndex(nextIndex);
      setFallbackNotice(nextIndex >= positiveCompanionSample.length ? "Sample conversation complete." : `Sample ${nextIndex} loaded.`);
    } catch (error) {
      setFallbackNotice(error instanceof Error ? error.message : "Sample could not be loaded. Please try again.");
    } finally {
      setSampleLoading(false);
    }
  }

  async function generateSessionReport() {
    if (reportLoading) return;
    setReportLoading(true);
    try {
      if (!sessionId) return;
      const result = await finishConversation(sessionId);
      if (result.report && typeof window !== "undefined") {
        window.sessionStorage.setItem("tdg-conversation-report", JSON.stringify(result.report));
        window.sessionStorage.setItem("tdg-last-report-kind", "conversation");
      }
      setSessionReport(result.report as CompanionSessionReport);
      setReportOpen(true);
      setConversationFinished(true);
      setFallbackNotice("");
      router.push("/report");
    } catch (error) {
      setFallbackNotice(error instanceof Error ? error.message : "Report could not be generated. Please try again.");
    } finally {
      setReportLoading(false);
    }
  }

  function toggleRecording() {
    if (recording) {
      setRecording(false);
      setVoiceCaptured(true);
      return;
    }
    setRecording(true);
    setVoiceCaptured(false);
  }

  function sendVoicePlaceholder() {
    setVoiceCaptured(false);
    setRecording(false);
    send("Voice reflection captured. In this demo, I will add a short text note to continue.");
  }

  if (reportLoading) {
    return (
      <section
        aria-live="polite"
        className={cx(
          "flex h-[22rem] items-center justify-center rounded-[2rem] border p-6 shadow-[0_24px_80px_rgba(14,54,72,0.16)] backdrop-blur-2xl",
          mode === "Deep" ? "border-sky-200/20 bg-[#071f34]/95 text-sky-50" : "border-white/55 bg-[#edf8f7] text-ink"
        )}
        ref={reportLoadingRef}
        role="status"
      >
        <div className={cx("flex max-w-sm flex-col items-center rounded-[1.5rem] border px-8 py-7 text-center", mode === "Deep" ? "border-sky-100/20 bg-[#0b2d45] shadow-[0_24px_90px_rgba(4,25,42,0.4)]" : "border-reef/18 bg-white shadow-[0_24px_90px_rgba(17,67,83,0.18)]")}>
          <LoaderCircle aria-hidden="true" className={cx("h-10 w-10 animate-spin", mode === "Deep" ? "text-cyan-100" : "text-reef")} />
          <p className={cx("mt-4 text-lg font-semibold", mode === "Deep" ? "text-white" : "text-ink")}>Generating your report</p>
          <p className={cx("mt-2 text-sm leading-6", mode === "Deep" ? "text-sky-50/68" : "text-ink/58")}>Your conversation is being analyzed. This may take a moment.</p>
        </div>
      </section>
    );
  }

  return (
    <section className={cx("relative rounded-[2rem] border p-4 shadow-[0_24px_80px_rgba(14,54,72,0.16)] backdrop-blur-2xl md:p-5", mode === "Deep" ? "border-sky-200/20 bg-[#071f34]/82 text-sky-50" : "border-white/55 bg-white/66 text-ink")}>
      <div
        aria-label="Conversation messages"
        className="max-h-[55vh] min-h-[16rem] space-y-4 overflow-y-auto overscroll-contain pr-1 md:min-h-[22rem]"
        ref={messagesViewportRef}
        role="log"
      >
        <AnimatePresence initial={false}>
          {messages.map((message, index) => (
            <motion.div
              animate={{ opacity: 1, y: 0 }}
              className={cx("flex", message.role === "user" ? "justify-end" : "justify-start")}
              exit={{ opacity: 0, y: 8 }}
              initial={{ opacity: 0, y: 8 }}
              key={`${message.role}-${index}-${message.content.slice(0, 12)}`}
              transition={{ duration: 0.25 }}
            >
              <div
                className={cx(
                  "max-w-[82%] whitespace-pre-line rounded-[1.35rem] px-5 py-4 shadow-soft",
                  message.role === "user"
                    ? "bg-reef text-lg leading-[1.62] text-white"
                    : mode === "Deep"
                      ? "border border-sky-200/16 bg-[#0b2d45]/86 text-base leading-6 text-sky-50/90"
                      : "border border-white/62 bg-white/76 text-base leading-6 text-ink/72"
                )}
              >
                <div className="text-base leading-[0] [&_ol]:[counter-reset:activity] [&_ol]:grid [&_ol]:grid-cols-1 [&_ol]:gap-y-1 [&_ol]:list-none [&_ol]:pl-0 [&_ol>li]:grid [&_ol>li]:grid-cols-[1.25rem_minmax(0,1fr)] [&_ol>li]:[counter-increment:activity] [&_ol>li]:before:col-start-1 [&_ol>li]:before:row-start-1 [&_ol>li]:before:content-[counter(activity)'.'] [&_ol>li>p]:col-start-2 [&_ol>li>ul]:col-start-2 [&_ol>li>ul]:grid [&_ol>li>ul]:grid-cols-1 [&_ol>li>ul]:list-none [&_ol>li>ul]:gap-x-4 [&_ol>li>ul]:gap-y-1 [&_ol>li>ul]:pl-3 [&_ol>li>ul>li]:text-sm [&_ol>li>ul>li]:leading-5 [&_ol>li>p]:leading-5 [&_ol>li>p]:mb-1">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    p: ({ children }) => <p className="mb-1 leading-5 last:mb-0">{children}</p>,
                    h1: ({ children }) => <h1 className="mb-1.5 text-base font-semibold leading-6">{children}</h1>,
                    h2: ({ children }) => <h2 className="mb-1 mt-3 text-sm font-semibold leading-5 first:mt-0">{children}</h2>,
                    h3: ({ children }) => <h3 className="mb-1 mt-2 text-sm font-semibold leading-5">{children}</h3>,
                    ul: ({ children }) => <ul className="mb-1 list-disc space-y-0 pl-4 last:mb-0">{children}</ul>,
                    ol: ({ children }) => <ol className="mb-1 pl-0 last:mb-0">{children}</ol>,
                    li: ({ children }) => <li className="pl-0 leading-4">{children}</li>,
                    a: ({ href, children }) => href && /^https?:\/\//i.test(href)
                      ? <a className="font-semibold underline underline-offset-2" href={href} rel="noreferrer" target="_blank">{children}</a>
                      : <span>{children}</span>,
                    strong: ({ children }) => <strong className="font-semibold text-current">{children}</strong>,
                  }}
                >
                  {message.content}
                </ReactMarkdown>
                </div>
                {message.role === "companion" && Boolean(message.meta?.citations?.length) && (
                  <div className={cx("mt-4 border-t pt-3 text-xs leading-5", mode === "Deep" ? "border-sky-100/15 text-sky-50/65" : "border-ink/10 text-ink/60")}>
                    <p className="font-semibold">Sources</p>
                    {message.meta?.citations?.map((citation) => (
                      <p className="mt-1" key={citation.source_url}>
                        <a
                          className="font-semibold underline underline-offset-2"
                          href={citation.source_url}
                          rel="noreferrer"
                          target="_blank"
                        >
                          {citation.name}
                        </a>
                        <span>
                          {citation.source_name === "Web search" ? " · Retrieved " : " · Verified "}
                          {citation.verified_at}
                        </span>
                      </p>
                    ))}
                  </div>
                )}
                {message.role === "companion" && message.meta?.workflowStep && (
                  <span className="mt-2 block text-xs font-semibold opacity-55">
                    Phase {message.meta.workflowStep.phase} · Q{message.meta.workflowStep.question_number}
                  </span>
                )}
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
        {sending && (
          <div className="flex justify-start">
            <div className={cx("rounded-full px-4 py-2 text-base", mode === "Deep" ? "bg-sky-100/10 text-sky-50/60" : "bg-white/62 text-ink/46")}>
              Thinking...
            </div>
          </div>
        )}
      </div>

      {canUseSamples && (
        <div className="mt-5 flex flex-wrap gap-2">
          <button
            className={cx(
              "inline-flex items-center gap-1.5 rounded-full border px-3 py-2 text-xs font-semibold transition hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-60",
              mode === "Deep"
                ? "border-cyan-100/18 bg-cyan-100/8 text-cyan-50/78 hover:bg-cyan-100/14"
                : "border-reef/18 bg-reef/8 text-reef hover:bg-reef/14"
            )}
            disabled={sending || sampleLoading || conversationFinished || !sessionId}
            onClick={loadSampleConversation}
            type="button"
          >
            <Sparkles aria-hidden="true" className="h-3.5 w-3.5" />
            {sampleIndex >= positiveCompanionSample.length
              ? "Sample complete"
              : sampleLoading
                ? "Loading sample..."
                : `Load sample ${sampleIndex + 1}/${positiveCompanionSample.length}`}
          </button>
          {retrievalTestSamples.map((sample) => (
            <button
              className={cx(
                "rounded-full border px-3 py-2 text-xs font-semibold transition hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-60",
                mode === "Deep"
                  ? "border-cyan-100/18 bg-cyan-100/8 text-cyan-50/78 hover:bg-cyan-100/14"
                  : "border-reef/18 bg-reef/8 text-reef hover:bg-reef/14"
              )}
              disabled={sending || sampleLoading || conversationFinished || !sessionId}
              key={sample.label}
              onClick={() => {
                send(sample.message);
              }}
              type="button"
            >
              {sample.label}
            </button>
          ))}
        </div>
      )}

      {messages.some((message) => message.role === "user") && !conversationFinished && (
        <button
          className={cx("mt-4 w-full rounded-full border px-4 py-3 text-sm font-semibold transition hover:-translate-y-0.5", mode === "Deep" ? "border-cyan-100/18 bg-cyan-100/8 text-cyan-50/78" : "border-reef/18 bg-reef/8 text-reef")}
          disabled={reportLoading || sampleLoading}
          onClick={generateSessionReport}
          type="button"
        >
          {reportLoading ? <><LoaderCircle aria-hidden="true" className="mr-2 inline h-4 w-4 animate-spin" /> Generating report...</> : "Finish conversation and generate report"}
        </button>
      )}

      {conversationFinished && (
        <p className={cx("mt-4 rounded-full border px-4 py-3 text-center text-sm font-semibold", mode === "Deep" ? "border-cyan-100/18 bg-cyan-100/8 text-cyan-50/78" : "border-reef/18 bg-reef/8 text-reef")}>
          Conversation finished. Your reflection report is ready.
        </p>
      )}

      {fallbackNotice && (
        <p className={cx("mt-3 text-xs font-semibold", mode === "Deep" ? "text-sky-50/44" : "text-ink/40")}>
          {fallbackNotice}
        </p>
      )}

      <div className="mt-4 grid grid-cols-2 gap-2 rounded-full border border-white/36 bg-white/16 p-1">
        <button
          className={cx("inline-flex items-center justify-center gap-2 rounded-full px-3 py-2 text-sm font-semibold transition", inputMode === "text" ? "bg-white/76 text-ink shadow-soft" : mode === "Deep" ? "text-sky-50/56" : "text-ink/48")}
          disabled={conversationFinished || sampleLoading}
          onClick={() => setInputMode("text")}
          type="button"
        >
          <FileText aria-hidden="true" className="h-4 w-4" />
          Text
        </button>
        <button
          className={cx("inline-flex items-center justify-center gap-2 rounded-full px-3 py-2 text-sm font-semibold transition", inputMode === "voice" ? "bg-white/76 text-ink shadow-soft" : mode === "Deep" ? "text-sky-50/56" : "text-ink/48")}
          disabled={conversationFinished || sampleLoading}
          onClick={() => setInputMode("voice")}
          type="button"
        >
          <Mic aria-hidden="true" className="h-4 w-4" />
          Voice
        </button>
      </div>

      <form
        className={cx("mt-4", inputMode === "text" ? "flex gap-2" : "hidden")}
        onSubmit={(event) => {
          event.preventDefault();
          send(draft);
        }}
      >
        <input
          className={cx(
            "min-h-14 flex-1 rounded-full border px-5 text-lg outline-none transition focus:ring-2",
            mode === "Deep"
              ? "border-sky-100/18 bg-white/10 text-white placeholder:text-sky-50/36 focus:border-sky-100/28 focus:ring-sky-100/12"
              : "border-white/60 bg-white/72 text-ink placeholder:text-ink/34 focus:border-reef/40 focus:ring-reef/18"
          )}
          disabled={conversationFinished || sampleLoading}
          onChange={(event) => setDraft(event.target.value)}
          placeholder={mode === "Deep" ? "What feels familiar here?" : "Write a few words..."}
          value={draft}
        />
        <button className="flex h-12 w-12 items-center justify-center rounded-full bg-reef text-white shadow-glow transition hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-60" disabled={sending || sampleLoading || conversationFinished} type="submit">
          <Send aria-hidden="true" className="h-4 w-4" />
          <span className="sr-only">Send</span>
        </button>
      </form>

      {inputMode === "voice" && (
        <div className={cx("mt-4 rounded-[1.3rem] border p-4", mode === "Deep" ? "border-sky-100/16 bg-white/7" : "border-white/58 bg-white/46")}>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className={cx("text-base font-semibold", mode === "Deep" ? "text-white" : "text-ink")}>Voice reflection</p>
              <p className={cx("mt-1 text-sm", mode === "Deep" ? "text-sky-50/50" : "text-ink/46")}>
                Local placeholder. No speech-to-text or voice analysis.
              </p>
            </div>
            <button
              className={cx("inline-flex items-center justify-center gap-2 rounded-full px-4 py-3 text-sm font-semibold", recording ? "bg-coral text-white" : "bg-reef text-white")}
              onClick={toggleRecording}
              type="button"
            >
              {recording ? <Square aria-hidden="true" className="h-4 w-4" /> : <Mic aria-hidden="true" className="h-4 w-4" />}
              {recording ? "Stop" : "Record"}
            </button>
          </div>
          {(recording || voiceCaptured) && (
            <div className={cx("mt-4 rounded-full border px-4 py-3 text-sm font-semibold", mode === "Deep" ? "border-sky-100/14 bg-sky-100/8 text-sky-50/66" : "border-reef/18 bg-reef/8 text-reef")}>
              {recording ? "Recording locally..." : "Voice reflection captured."}
            </div>
          )}
          {voiceCaptured && (
            <button
              className="mt-3 w-full rounded-full bg-reef px-4 py-3 text-sm font-semibold text-white shadow-glow transition hover:-translate-y-0.5"
              onClick={sendVoicePlaceholder}
              type="button"
            >
              Continue with voice note
            </button>
          )}
        </div>
      )}

      <p className={cx("mt-3 text-center text-xs", mode === "Deep" ? "text-sky-50/42" : "text-ink/38")}>
        Local reflection only. Not diagnosis or therapy.
      </p>

      {reportOpen && sessionReport && (
        <SessionReportModal mode={mode} onClose={() => setReportOpen(false)} report={sessionReport} />
      )}
    </section>
  );
}

function SessionReportModal({
  mode,
  onClose,
  report
}: {
  mode: CompanionMode;
  onClose: () => void;
  report: CompanionSessionReport;
}) {
  const isDeep = mode === "Deep";
  const generatedAt = formatReportDate(report.generatedAt || report.timestamp);
  const displayMode = report.mode || (isDeep ? "Deeper reflection" : "Light check-in");
  const mainTopic = report.mainTopic || report.topic || "Companion reflection";
  const todaySummary =
    report.todaySummary ||
    report.talkedAbout ||
    "Today's conversation continued a local self-awareness reflection.";
  const comparisonCards = [
    {
      title: "Repeated thread",
      value:
        report.repeatedThread ||
        report.comparisonWithPrevious ||
        "A possible repeated thread is still forming across saved reflections."
    },
    {
      title: "What is new today",
      value:
        report.newToday ||
        "This conversation added one more point of self-observation."
    },
    {
      title: "Possible shift",
      value:
        report.possibleShift ||
        report.whatSeemsToBeChanging ||
        "The user may be noticing the pattern before reacting automatically."
    }
  ];
  const timeline = normalizeTimeline(report.timeline);
  const patternTracking = normalizePatternTracking(report.patternTracking);
  const conversationMap = normalizeConversationMap(report.conversationMap, mainTopic);
  const earlierPattern = normalizeList(report.earlierPattern, [
    "pressure around performance",
    "linking progress with self-expectation",
    "pushing through or delaying when overwhelmed"
  ]);
  const todaysMovement = normalizeList(report.todaysMovement, [
    "noticed one possible interpretation",
    "kept the next step concrete",
    "left room for an alternative view"
  ]);
  const nextQuestion =
    report.nextReflectionQuestion ||
    report.nextReflection ||
    "What did you notice faster this time than before?";
  const suggestedPrompt =
    report.suggestedFollowUpPrompt ||
    "Help me separate what happened from what I assumed.";

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-ink/42 p-3 backdrop-blur-md md:p-6">
      <motion.div
        animate={{ opacity: 1, y: 0, scale: 1 }}
        className={cx(
          "max-h-[92vh] w-full max-w-5xl overflow-y-auto rounded-[2rem] border shadow-[0_30px_100px_rgba(0,10,24,0.30)]",
          isDeep
            ? "border-sky-100/18 bg-[#071f34] text-sky-50"
            : "border-white/80 bg-[#f8fcfb] text-ink"
        )}
        initial={{ opacity: 0, y: 18, scale: 0.98 }}
      >
        <div className={cx("border-b p-6 md:p-8", isDeep ? "border-sky-100/12 bg-white/[0.03]" : "border-ink/8 bg-white/64")}>
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/70" : "text-reef")}>
                Session reflection
              </p>
              <h3 className="mt-2 text-3xl font-semibold tracking-normal md:text-5xl">
                Conversation Reflection Report
              </h3>
              <p className={cx("mt-3 max-w-2xl text-base leading-7 md:text-lg", isDeep ? "text-sky-50/66" : "text-ink/58")}>
                A summary of this conversation and how it connects with your previous reflections.
              </p>
            </div>
            <button className="rounded-full border border-current/16 p-2 opacity-70 transition hover:opacity-100" onClick={onClose} type="button">
              <X aria-hidden="true" className="h-4 w-4" />
              <span className="sr-only">Close report</span>
            </button>
          </div>

          <div className="mt-6 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <MetaPill isDeep={isDeep} label="Conversation" value={`#${report.conversationNumber}`} />
            <MetaPill isDeep={isDeep} label="Generated" value={generatedAt} />
            <MetaPill isDeep={isDeep} label="Mode" value={displayMode} />
            <MetaPill isDeep={isDeep} label="Main topic" value={mainTopic} />
          </div>

          <details className={cx("mt-4 rounded-2xl border px-4 py-3 text-sm", isDeep ? "border-sky-100/12 bg-white/[0.04] text-sky-50/58" : "border-ink/8 bg-white/60 text-ink/50")}>
            <summary className="cursor-pointer font-semibold">Local report details</summary>
            <p className="mt-2 leading-6">
              Source: local FastAPI backend. Logic: rule-based pattern summary using saved demo sessions only.
            </p>
          </details>
        </div>

        <div className="grid gap-5 p-6 md:p-8">
          <section className={cx("rounded-[1.6rem] border p-5 md:p-6", isDeep ? "border-cyan-100/14 bg-cyan-100/8" : "border-reef/12 bg-white")}>
            <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/72" : "text-reef")}>
              Executive summary
            </p>
            <h4 className="mt-2 text-2xl font-semibold">Today&apos;s reflection in one sentence</h4>
            <p className={cx("mt-3 text-lg leading-8", isDeep ? "text-sky-50/76" : "text-ink/68")}>
              {todaySummary}
            </p>
          </section>

          <section>
            <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/64" : "text-reef")}>
                  Longitudinal comparison
                </p>
                <h4 className="mt-1 text-2xl font-semibold">Compared with earlier reflections</h4>
              </div>
              <p className={cx("max-w-sm text-sm", isDeep ? "text-sky-50/48" : "text-ink/46")}>
                Cautious local summary using saved demo reflections.
              </p>
            </div>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              {comparisonCards.map((item) => (
                <ReportCard isDeep={isDeep} key={item.title} title={item.title} value={item.value} />
              ))}
            </div>
          </section>

          <section className={cx("rounded-[1.6rem] border p-5 md:p-6", isDeep ? "border-sky-100/12 bg-white/[0.035]" : "border-ink/8 bg-white/70")}>
            <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/64" : "text-reef")}>
                  Timeline
                </p>
                <h4 className="mt-1 text-2xl font-semibold">Reflection timeline</h4>
              </div>
              <p className={cx("text-sm", isDeep ? "text-sky-50/48" : "text-ink/44")}>
                Session 1 to today
              </p>
            </div>
            <div className="relative mt-5 grid gap-3 md:grid-cols-3">
              <div className={cx("absolute left-[16%] right-[16%] top-5 hidden h-px md:block", isDeep ? "bg-cyan-100/22" : "bg-reef/18")} />
              {timeline.map((item, index) => (
                <div className="relative" key={`${item.label}-${index}`}>
                  <div className={cx("mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full border-2 text-sm font-semibold", timelineNodeClass(item.state, isDeep))}>
                    {index + 1}
                  </div>
                  <div className={cx("rounded-2xl border p-4 text-center", isDeep ? "border-sky-100/12 bg-[#09263e]" : "border-ink/8 bg-white")}>
                    <p className="text-sm font-semibold">{item.label}</p>
                    <p className={cx("mt-1 text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/58" : "text-reef/70")}>
                      {item.type}
                    </p>
                    <p className={cx("mt-2 text-base font-semibold", isDeep ? "text-sky-50/84" : "text-ink/76")}>
                      {item.theme}
                    </p>
                    <span className={cx("mt-3 inline-flex rounded-full border px-3 py-1 text-xs font-semibold", isDeep ? "border-cyan-100/14 bg-cyan-100/8 text-cyan-50/72" : "border-reef/14 bg-reef/8 text-reef")}>
                      {item.tag}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <div className="grid gap-5 lg:grid-cols-[0.92fr_1.08fr]">
            <section className={cx("rounded-[1.6rem] border p-5 md:p-6", isDeep ? "border-sky-100/12 bg-white/[0.035]" : "border-ink/8 bg-white/70")}>
              <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/64" : "text-reef")}>
                Reflection markers
              </p>
              <h4 className="mt-1 text-2xl font-semibold">Pattern tracking</h4>
              <div className="mt-5 space-y-4">
                {patternTracking.map((item) => (
                  <PatternBar isDeep={isDeep} item={item} key={item.label} />
                ))}
              </div>
              <p className={cx("mt-5 text-sm", isDeep ? "text-sky-50/46" : "text-ink/44")}>
                These are reflection markers, not clinical scores.
              </p>
            </section>

            <section className={cx("rounded-[1.6rem] border p-5 md:p-6", isDeep ? "border-sky-100/12 bg-white/[0.035]" : "border-ink/8 bg-white/70")}>
              <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/64" : "text-reef")}>
                Current conversation map
              </p>
              <h4 className="mt-1 text-2xl font-semibold">Topic to new opening</h4>
              <div className="mt-5 grid gap-3 md:grid-cols-4">
                {conversationMap.map((item, index) => (
                  <div className="relative" key={item.label}>
                    <div className={cx("h-full rounded-2xl border p-4", isDeep ? "border-cyan-100/12 bg-[#09263e]" : "border-reef/10 bg-white")}>
                      <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/56" : "text-reef/70")}>
                        {item.label}
                      </p>
                      <p className={cx("mt-3 text-sm font-semibold leading-6", isDeep ? "text-sky-50/82" : "text-ink/72")}>
                        {item.value}
                      </p>
                    </div>
                    {index < conversationMap.length - 1 && (
                      <span className={cx("absolute -right-2 top-1/2 hidden -translate-y-1/2 rounded-full px-2 py-1 text-[10px] font-semibold md:block", isDeep ? "bg-cyan-100/14 text-cyan-50/70" : "bg-reef/10 text-reef")}>
                        to
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </section>
          </div>

          <section className={cx("rounded-[1.6rem] border p-5 md:p-6", isDeep ? "border-sky-100/12 bg-white/[0.035]" : "border-ink/8 bg-white/70")}>
            <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/64" : "text-reef")}>
              Change signal
            </p>
            <h4 className="mt-1 text-2xl font-semibold">What changed from previous sessions?</h4>
            <div className="mt-5 grid gap-4 md:grid-cols-2">
              <ChangeColumn isDeep={isDeep} items={earlierPattern} title="Earlier pattern" />
              <ChangeColumn isDeep={isDeep} items={todaysMovement} title="Today's possible movement" />
            </div>
          </section>

          <section className={cx("rounded-[1.6rem] border p-5 md:p-6", isDeep ? "border-cyan-100/16 bg-cyan-100/8" : "border-reef/12 bg-white")}>
            <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/70" : "text-reef")}>
              Next reflection
            </p>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              <NextReflectionBlock isDeep={isDeep} label="Question" value={nextQuestion} />
              <NextReflectionBlock isDeep={isDeep} label="Small next step" value={report.smallNextStep} />
              <NextReflectionBlock isDeep={isDeep} label="Suggested prompt" value={suggestedPrompt} />
            </div>
          </section>

          <div className={cx("flex flex-col gap-3 border-t pt-5 sm:flex-row sm:items-center sm:justify-between", isDeep ? "border-sky-100/12" : "border-ink/8")}>
            <p className={cx("text-sm leading-6", isDeep ? "text-sky-50/46" : "text-ink/42")}>
              {report.disclaimer || "This is a reflection summary, not diagnosis or therapy."}
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                className={cx("rounded-full px-4 py-2 text-sm font-semibold transition hover:-translate-y-0.5", isDeep ? "bg-cyan-100/14 text-cyan-50" : "bg-reef text-white")}
                onClick={onClose}
                type="button"
              >
                Continue this topic
              </button>
              <Link
                className={cx("rounded-full border px-4 py-2 text-sm font-semibold transition hover:-translate-y-0.5", isDeep ? "border-cyan-100/18 text-cyan-50/78" : "border-reef/18 text-reef")}
                href="/memory"
              >
                View Memory
              </Link>
            </div>
          </div>
        </div>
      </motion.div>
    </div>
  );
}

function MetaPill({
  isDeep,
  label,
  value
}: {
  isDeep: boolean;
  label: string;
  value: string;
}) {
  return (
    <div className={cx("rounded-2xl border px-4 py-3", isDeep ? "border-sky-100/12 bg-white/[0.035]" : "border-ink/8 bg-white/70")}>
      <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/52" : "text-reef/70")}>{label}</p>
      <p className="mt-1 truncate text-sm font-semibold">{value}</p>
    </div>
  );
}

function ReportCard({
  isDeep,
  title,
  value
}: {
  isDeep: boolean;
  title: string;
  value: string;
}) {
  return (
    <div className={cx("rounded-[1.35rem] border p-4", isDeep ? "border-sky-100/12 bg-white/[0.035]" : "border-ink/8 bg-white/76")}>
      <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/60" : "text-reef")}>{title}</p>
      <p className={cx("mt-3 text-base leading-7", isDeep ? "text-sky-50/76" : "text-ink/66")}>{value}</p>
    </div>
  );
}

function PatternBar({
  isDeep,
  item
}: {
  isDeep: boolean;
  item: { label: string; value: number; note: string };
}) {
  const value = clamp(item.value, 0, 5);
  const width = `${(value / 5) * 100}%`;

  return (
    <div>
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold">{item.label}</p>
        <p className={cx("text-xs font-semibold", isDeep ? "text-cyan-100/56" : "text-reef/70")}>{value}/5</p>
      </div>
      <div className={cx("mt-2 h-2 rounded-full", isDeep ? "bg-sky-100/10" : "bg-reef/10")}>
        <div className={cx("h-2 rounded-full", isDeep ? "bg-cyan-100/70" : "bg-reef/70")} style={{ width }} />
      </div>
      <p className={cx("mt-1 text-xs leading-5", isDeep ? "text-sky-50/42" : "text-ink/42")}>{item.note}</p>
    </div>
  );
}

function ChangeColumn({
  isDeep,
  items,
  title
}: {
  isDeep: boolean;
  items: string[];
  title: string;
}) {
  return (
    <div className={cx("rounded-2xl border p-4", isDeep ? "border-sky-100/12 bg-[#09263e]" : "border-ink/8 bg-white")}>
      <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/58" : "text-reef/70")}>{title}</p>
      <ul className="mt-3 space-y-2">
        {items.map((item) => (
          <li className={cx("flex gap-2 text-sm leading-6", isDeep ? "text-sky-50/76" : "text-ink/64")} key={item}>
            <span className={cx("mt-2 h-1.5 w-1.5 shrink-0 rounded-full", isDeep ? "bg-cyan-100/72" : "bg-reef/70")} />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function NextReflectionBlock({
  isDeep,
  label,
  value
}: {
  isDeep: boolean;
  label: string;
  value: string;
}) {
  return (
    <div className={cx("rounded-2xl border p-4", isDeep ? "border-cyan-100/12 bg-[#09263e]" : "border-reef/10 bg-white")}>
      <p className={cx("text-xs font-semibold uppercase tracking-normal", isDeep ? "text-cyan-100/58" : "text-reef/70")}>{label}</p>
      <p className={cx("mt-3 text-base font-semibold leading-7", isDeep ? "text-sky-50/84" : "text-ink/74")}>{value}</p>
    </div>
  );
}

function normalizeTimeline(items?: CompanionSessionReport["timeline"]) {
  const source = items?.length
    ? items
    : [
        { label: "Session 1", type: "Assessment", theme: "earlier reflection", tag: "past", state: "complete" },
        { label: "Session 2", type: "Companion", theme: "current topic", tag: "now", state: "today" },
        { label: "Session 3", type: "Future reflection", theme: "future reflection", tag: "next", state: "future" }
      ];

  return source.slice(0, 3).map((item, index) => ({
    label: item.label || (index === 2 ? "Today" : `Session ${index + 1}`),
    type: item.type || "Reflection",
    theme: item.theme || "reflection",
    tag: item.tag || "reflection",
    state: item.state || (index === source.length - 1 ? "today" : "complete")
  }));
}

function normalizePatternTracking(items?: CompanionSessionReport["patternTracking"]) {
  return items?.length
    ? items
    : [
        { label: "Event clarity", value: 3, note: "The topic is concrete enough to revisit." },
        { label: "Feeling named", value: 2, note: "Feeling language can be added later." },
        { label: "Pattern noticed", value: 3, note: "A possible thread is visible." },
        { label: "Alternative view", value: 2, note: "Another interpretation can be explored." },
        { label: "Next step", value: 3, note: "The next action stays small." }
      ];
}

function normalizeConversationMap(items: CompanionSessionReport["conversationMap"], topic: string) {
  return items?.length
    ? items
    : [
        { label: "Trigger / Topic", value: topic },
        { label: "Interpretation", value: "A possible pattern is still forming" },
        { label: "Response tendency", value: "Pause before the next response" },
        { label: "New opening", value: "Choose one concrete next step" }
      ];
}

function normalizeList(items: string[] | undefined, fallback: string[]) {
  return items?.length ? items.slice(0, 3) : fallback;
}

function timelineNodeClass(state: string | undefined, isDeep: boolean) {
  if (state === "future") {
    return isDeep
      ? "border-sky-100/18 bg-transparent text-sky-50/40"
      : "border-ink/12 bg-transparent text-ink/38";
  }
  if (state === "today") {
    return isDeep
      ? "border-cyan-100/70 bg-cyan-100/18 text-cyan-50"
      : "border-reef bg-reef text-white";
  }
  return isDeep
    ? "border-sky-100/30 bg-sky-100/8 text-sky-50/74"
    : "border-reef/22 bg-reef/8 text-reef";
}

function formatReportDate(value?: string) {
  if (!value) return "Just now";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit"
  }).format(date);
}

function clamp(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, Math.round(value)));
}
