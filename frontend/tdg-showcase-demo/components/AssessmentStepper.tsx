"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, ArrowRight, FileText, LoaderCircle, Mic, Sparkles, Video } from "lucide-react";
import { Button } from "@/components/Button";
import { MirrorPanel } from "@/components/MirrorPanel";
import { SurfaceRipples } from "@/components/SurfaceRipples";
import { AssessmentAnswers, assessmentQuestions, sampleStudentReflection } from "@/data/demoAssessment";
import { submitAssessment } from "@/lib/api-client";
import { blankAnswers, buildAndSaveReport, saveAssessmentAnswers } from "@/lib/demo-state";
import { cx } from "@/lib/utils";

type Modality = "video" | "voice" | "text";

const visibleQuestions = assessmentQuestions.filter((item) => item.id !== "freeReflection");

const modalities: Array<{
  id: Modality;
  title: string;
  line: string;
  status: string;
  icon: typeof Video;
}> = [
  {
    id: "video",
    title: "Record video",
    line: "Use a short video reflection.",
    status: "Demo placeholder",
    icon: Video
  },
  {
    id: "voice",
    title: "Record voice",
    line: "Speak your reflection.",
    status: "Demo placeholder",
    icon: Mic
  },
  {
    id: "text",
    title: "Write text",
    line: "Type your reflection.",
    status: "Available now",
    icon: FileText
  }
];

export function AssessmentStepper() {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [ripple, setRipple] = useState(0);
  const [finishing, setFinishing] = useState(false);
  const [fallbackNotice, setFallbackNotice] = useState("");
  const [answers, setAnswers] = useState(blankAnswers);
  const [modality, setModality] = useState<Modality>("text");
  const question = visibleQuestions[step];
  const clarity = useMemo(() => 0.62 + step * 0.08, [step]);

  function updateAnswer(value: string) {
    setAnswers((current) => ({ ...current, [question.id]: value }));
  }

  function move(nextStep: number) {
    setRipple((current) => current + 1);
    setStep(nextStep);
  }

  function loadSampleReflection() {
    setAnswers(sampleStudentReflection);
    setStep(0);
    setRipple((current) => current + 1);
    setModality("text");
    setFallbackNotice("Sample loaded.");
  }

  async function submitAnswers(nextAnswers: AssessmentAnswers) {
    setFinishing(true);
    try {
      const result = await submitAssessment(nextAnswers);
      saveAssessmentAnswers(nextAnswers);
      window.sessionStorage.setItem("tdg-last-report-kind", "assessment");
      setFallbackNotice("Using local backend.");
    } catch {
      buildAndSaveReport(nextAnswers);
      window.sessionStorage.setItem("tdg-last-report-kind", "assessment");
      setFallbackNotice("Fallback mode.");
    }
    window.setTimeout(() => router.push("/report"), 520);
  }

  async function next() {
    setRipple((current) => current + 1);
    if (step < visibleQuestions.length - 1) {
      setStep((current) => current + 1);
      return;
    }

    await submitAnswers(answers);
  }

  return (
    <section className="relative mx-auto min-h-[calc(100vh-8rem)] max-w-5xl px-5 py-12">
      {finishing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#edf8f7] px-5" role="status" aria-live="polite">
          <div className="flex max-w-sm flex-col items-center rounded-[1.5rem] border border-reef/18 bg-white px-8 py-7 text-center shadow-[0_24px_90px_rgba(17,67,83,0.24)]">
            <LoaderCircle aria-hidden="true" className="h-10 w-10 animate-spin text-reef" />
            <p className="mt-4 text-lg font-semibold text-ink">Generating your report</p>
            <p className="mt-2 text-sm leading-6 text-ink/56">Your reflection is being analyzed. This may take a moment.</p>
          </div>
        </div>
      )}
      <SurfaceRipples className="absolute inset-0" intensity="clear" pulseKey={ripple} />
      <div className="relative">
        <div className="mx-auto mb-8 max-w-3xl text-center">
          <p className="text-sm font-semibold text-reef">Assessment</p>
          <h1 className="mt-3 text-balance text-5xl font-semibold leading-[1.04] text-ink md:text-7xl">
            Start your assessment.
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-lg leading-8 text-ink/56">
            Choose how you want to reflect today.
          </p>
        </div>

        <div className="mx-auto mb-5 grid max-w-4xl gap-3 md:grid-cols-3">
          {modalities.map((item) => {
            const Icon = item.icon;
            const active = item.id === modality;
            return (
              <button
                className={cx(
                  "min-h-[12rem] rounded-[1.7rem] border p-5 text-left shadow-[0_22px_70px_rgba(17,67,83,0.12)] backdrop-blur-2xl transition hover:-translate-y-0.5",
                  active
                    ? "border-reef/28 bg-white/74"
                    : "border-white/58 bg-white/42 hover:bg-white/58"
                )}
                key={item.id}
                onClick={() => {
                  setModality(item.id);
                  setFallbackNotice("");
                }}
                type="button"
              >
                <span className={cx("flex h-12 w-12 items-center justify-center rounded-2xl", active ? "bg-reef text-white" : "bg-white/62 text-reef")}>
                  <Icon aria-hidden="true" className="h-5 w-5" />
                </span>
                <h2 className="mt-6 text-2xl font-semibold text-ink">{item.title}</h2>
                <p className="mt-2 text-sm leading-6 text-ink/58">{item.line}</p>
                <p className={cx("mt-4 inline-flex rounded-full px-3 py-1 text-xs font-semibold", item.id === "text" ? "bg-reef/10 text-reef" : "bg-white/58 text-ink/42")}>
                  {item.status}
                </p>
              </button>
            );
          })}
        </div>

        <MirrorPanel clarity={clarity} className="mx-auto w-full max-w-3xl">
          {modality !== "text" ? (
            <div className="py-6 text-center">
              <p className="text-sm font-semibold text-reef">
                {modality === "video" ? "Video" : "Voice"} is a placeholder in this demo.
              </p>
              <h2 className="mx-auto mt-3 max-w-xl text-balance text-3xl font-semibold leading-tight text-ink md:text-4xl">
                Text reflection is available now.
              </h2>
              <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-ink/54">
                Future versions can add more cues. This local version only uses what you write.
              </p>
              <Button className="mt-6" onClick={() => setModality("text")}>
                Write text <ArrowRight aria-hidden="true" className="h-4 w-4" />
              </Button>
            </div>
          ) : (
            <>
              <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
                <div className="flex flex-1 gap-1.5">
                  {visibleQuestions.map((item, index) => (
                    <span
                      className={index <= step ? "h-1.5 flex-1 rounded-full bg-reef/70" : "h-1.5 flex-1 rounded-full bg-ink/10"}
                      key={item.id}
                    />
                  ))}
                </div>
                <button
                  className="rounded-full border border-white/58 bg-white/44 px-3 py-1.5 text-xs font-semibold text-ink/54 transition hover:bg-white/68"
                  disabled={finishing}
                  onClick={loadSampleReflection}
                  type="button"
                >
                  <span className="flex items-center gap-1.5">
                    <Sparkles aria-hidden="true" className="h-3.5 w-3.5 text-reef" />
                    Load sample
                  </span>
                </button>
              </div>

              <AnimatePresence mode="wait">
                <motion.div
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  initial={{ opacity: 0, y: 12 }}
                  key={question.id}
                  transition={{ duration: 0.34, ease: "easeOut" }}
                >
                  <p className="text-xs font-semibold uppercase tracking-normal text-reef">
                    Step {step + 1} of {visibleQuestions.length}
                  </p>
                  <h2 className="mt-3 text-balance text-3xl font-semibold leading-tight text-ink md:text-4xl">
                    {question.question}
                  </h2>
                  <textarea
                    className="mt-6 min-h-[170px] w-full rounded-[1.35rem] border border-white/65 bg-white/62 p-5 text-base leading-7 text-ink shadow-soft outline-none transition placeholder:text-ink/32 focus:border-reef/42 focus:ring-2 focus:ring-reef/18"
                    onChange={(event) => updateAnswer(event.target.value)}
                    placeholder={question.placeholder}
                    value={answers[question.id]}
                  />
                </motion.div>
              </AnimatePresence>

              {fallbackNotice && (
                <p className="mt-4 inline-flex rounded-full border border-white/54 bg-white/42 px-3 py-2 text-xs font-semibold text-ink/52">
                  {fallbackNotice}
                </p>
              )}

              <div className="mt-8 flex items-center justify-between gap-3">
                <Button disabled={step === 0 || finishing} onClick={() => move(Math.max(0, step - 1))} variant="ghost">
                  <ArrowLeft aria-hidden="true" className="h-4 w-4" /> Back
                </Button>
                <Button disabled={finishing} onClick={next}>
                  {step === visibleQuestions.length - 1 ? (
                    finishing ? <><LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> Generating...</> : "Generate report"
                  ) : "Next"}
                  {step < visibleQuestions.length - 1 && <ArrowRight aria-hidden="true" className="h-4 w-4" />}
                </Button>
              </div>
            </>
          )}
        </MirrorPanel>
      </div>
    </section>
  );
}
