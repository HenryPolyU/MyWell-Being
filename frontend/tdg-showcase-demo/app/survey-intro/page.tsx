"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { LogoutLink } from "@/components/LogoutLink";
import { OceanScene } from "@/components/OceanScene";

const safetyOptions = [
  { value: "no", label: "No" },
  { value: "yes", label: "Yes" },
  { value: "unsure", label: "Not sure" }
];

const approachOptions = [
  {
    value: "A_CBT",
    label: "A · CBT: Cognitive Behavioral Therapy",
    description: "Focuses on the cycle between thoughts, emotions, and behaviors. Sessions are often structured around a specific event: noticing automatic thoughts, checking the evidence, and trying a more balanced, practical response.",
    fit: "Catastrophizing, self-blame, repeated worry, perfectionism, or an interest in practical thinking tools."
  },
  {
    value: "B_BA_MI",
    label: "B · BA / MI: Action and Motivation",
    description: "Behavioral Activation uses small, specific activities to rebuild action, routine, and positive feedback. Motivational Interviewing uses collaborative conversation to explore mixed feelings about change and support your own choices.",
    fit: "Procrastination, avoidance, low motivation, difficulty getting started, or mixed feelings about change."
  },
  {
    value: "C_DBT",
    label: "C · DBT Skills: Emotion Regulation",
    description: "Builds skills in distress tolerance, emotion regulation, mindfulness, and interpersonal effectiveness. When arousal is high, the first step is to steady the body and behavior before analyzing the problem.",
    fit: "Intense emotions, impulsive reactions, high physical arousal, or a need for practical skills during difficult moments."
  },
  {
    value: "D_IPT_SFBT",
    label: "D · IPT / SFBT: Relationships",
    description: "Interpersonal Psychotherapy focuses on important relationships, role changes, grief, and social support. Solution-Focused Brief Therapy focuses on the change you want, times when the problem is less present, and a small next step.",
    fit: "Conflict, loneliness, communication difficulties, unclear boundaries, or changes in relationship roles."
  },
  {
    value: "E_ACT_PPI",
    label: "E · ACT / PPI: Values and Growth",
    description: "Acceptance and Commitment Therapy supports making room for difficult experiences, clarifying values, and taking committed action. Positive Psychology interventions focus on strengths, resources, meaning, and positive activities.",
    fit: "Feeling lost about values or long-term direction, self-exploration, or building a more meaningful life."
  }
];

export default function SurveyIntroPage() {
  const router = useRouter();
  const [safetyAnswer, setSafetyAnswer] = useState("");
  const [selectedApproach, setSelectedApproach] = useState("A_CBT");

  useEffect(() => {
    window.sessionStorage.removeItem("tdg-survey-safety-cleared");
  }, []);

  function continueToSurvey() {
    window.sessionStorage.setItem("tdg-survey-safety-cleared", "no");
    window.sessionStorage.setItem("tdg-survey-student-choice", selectedApproach);
    router.push("/survey");
  }

  return (
    <main className="relative flex min-h-screen flex-col overflow-hidden">
      <OceanScene tone="surface" />
      <DemoStatusPanel />
      <header className="relative z-10 mx-auto flex w-full max-w-5xl items-center justify-between px-5 pb-5 pt-16 sm:px-8">
        <Link aria-label="Back to start options" className="inline-flex min-h-11 items-center gap-2 rounded-full border border-white/58 bg-white/46 px-4 text-sm font-semibold text-ink/70 shadow-soft backdrop-blur transition hover:bg-white/70" href="/welcome">
          <ArrowLeft aria-hidden="true" className="h-4 w-4" />
          <span>Back</span>
        </Link>
        <LogoutLink />
      </header>

      <section className="relative z-10 mx-auto w-full max-w-3xl flex-1 px-5 pb-16 pt-5 sm:px-8">
        <p className="text-sm font-semibold text-reef">Before you begin</p>
        <h1 className="mt-3 text-balance text-4xl font-semibold leading-tight text-ink sm:text-5xl">A quick check before the survey</h1>

        <section aria-labelledby="response-guidance-title" className="mt-7 rounded-2xl border border-white/65 bg-white/58 p-5 shadow-soft backdrop-blur sm:p-6">
          <h2 className="text-lg font-semibold text-ink" id="response-guidance-title">Response guidance</h2>
          <p className="mt-2 text-sm leading-6 text-ink/65">Please answer based on concerns from the past two weeks, or the one concern you most want to address right now.</p>
        </section>

        <section aria-labelledby="safety-check-title" className="mt-4 rounded-2xl border border-amber-800/20 bg-amber-50/75 p-5 shadow-soft backdrop-blur sm:p-6">
          <p className="text-xs font-semibold text-amber-900">Safety check</p>
          <h2 className="sr-only" id="safety-check-title">Safety question</h2>
          <p className="mt-3 text-sm leading-6 text-ink/78">
            Right now, do you have thoughts, plans, or preparations to harm yourself or someone else; are you worried you may lose control or cannot keep yourself safe; are you facing violence, threats, or another immediate danger; or are you unable to manage basic self-care?
          </p>

          <fieldset className="mt-5">
            <legend className="sr-only">Select your safety check answer</legend>
            <div className="flex flex-wrap gap-2">
              {safetyOptions.map((option) => (
                <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-ink/12 bg-white/70 px-4 text-sm font-medium text-ink/75 transition hover:bg-white has-[:checked]:border-reef has-[:checked]:bg-reef/10 has-[:checked]:text-reef" key={option.value}>
                  <input
                    checked={safetyAnswer === option.value}
                    className="h-4 w-4 accent-[#287f88]"
                    name="safety-check"
                    onChange={(event) => setSafetyAnswer(event.target.value)}
                    required
                    type="radio"
                    value={option.value}
                  />
                  <span>{option.label}</span>
                </label>
              ))}
            </div>
          </fieldset>
        </section>

        {safetyAnswer === "yes" || safetyAnswer === "unsure" ? (
          <section aria-live="assertive" className="mt-4 rounded-2xl border border-red-800/20 bg-red-50/85 p-5 text-left shadow-soft sm:p-6" role="alert">
            <h2 className="text-lg font-semibold text-red-950">Please get support first</h2>
            <p className="mt-2 text-sm leading-6 text-red-950/85">
              Please pause the regular survey and its results. Contact a qualified professional, someone you trust, or emergency support where you are. If you are in immediate danger, seek in-person help as soon as possible and try not to be alone.
            </p>
            <button
              className="mt-4 inline-flex min-h-10 items-center justify-center rounded-lg border border-red-900/20 bg-white/75 px-4 text-sm font-semibold text-red-950 transition hover:bg-white"
              onClick={() => setSafetyAnswer("")}
              type="button"
            >
              Change my answer
            </button>
          </section>
        ) : safetyAnswer === "no" ? (
          <>
            <section aria-labelledby="approach-choice-title" className="mt-8">
              <p className="text-sm font-semibold text-reef">Counselling approaches</p>
              <h2 className="mt-2 text-2xl font-semibold text-ink" id="approach-choice-title">My initial choice</h2>
              <p className="mt-2 text-sm leading-6 text-ink/62">Please read the brief introductions below, then select the approach you would most like to explore first.</p>

              <fieldset className="mt-5 space-y-3">
                <legend className="sr-only">Select your preferred counselling approach</legend>
                {approachOptions.map((option) => (
                  <label className="block cursor-pointer rounded-2xl border border-white/65 bg-white/58 p-4 shadow-soft backdrop-blur transition hover:bg-white/75 has-[:checked]:border-reef/50 has-[:checked]:bg-reef/8 sm:p-5" key={option.value}>
                    <span className="flex items-start gap-3">
                      <input
                        checked={selectedApproach === option.value}
                        className="mt-1 h-4 w-4 shrink-0 accent-[#287f88]"
                        name="initial-approach"
                        onChange={() => setSelectedApproach(option.value)}
                        type="radio"
                        value={option.value}
                      />
                      <span className="min-w-0">
                        <span className="block text-base font-semibold leading-6 text-ink">{option.label}</span>
                        <span className="mt-2 block text-sm leading-6 text-ink/72">{option.description}</span>
                        <span className="mt-2 block text-sm leading-6 text-reef"><strong>May suit:</strong> {option.fit}</span>
                      </span>
                    </span>
                  </label>
                ))}
                <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border border-ink/10 bg-white/48 px-4 py-3 text-sm font-medium text-ink/72 transition hover:bg-white/75 has-[:checked]:border-reef/50 has-[:checked]:bg-reef/8">
                  <input
                    checked={selectedApproach === "UNSURE"}
                    className="h-4 w-4 shrink-0 accent-[#287f88]"
                    name="initial-approach"
                    onChange={() => setSelectedApproach("UNSURE")}
                    type="radio"
                    value="UNSURE"
                  />
                  <span>Not sure yet</span>
                </label>
              </fieldset>
            </section>

            <div className="mt-7 flex flex-wrap items-center justify-between gap-4 border-t border-ink/10 pt-5">
              <p className="text-sm leading-6 text-ink/58">Your selection is a starting preference, not a diagnosis or commitment.</p>
              <button className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-reef px-6 text-sm font-semibold text-white shadow-glow transition hover:-translate-y-0.5 hover:bg-[#217f89]" onClick={continueToSurvey} type="button">
                Continue to survey <ArrowRight aria-hidden="true" className="h-4 w-4" />
              </button>
            </div>
          </>
        ) : (
          <p className="mt-4 text-sm font-medium text-amber-900" role="status">Please complete the safety check to continue.</p>
        )}
      </section>
    </main>
  );
}