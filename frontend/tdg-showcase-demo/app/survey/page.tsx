"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Check, FlaskConical, LoaderCircle } from "lucide-react";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { LogoutLink } from "@/components/LogoutLink";
import { OceanScene } from "@/components/OceanScene";
import { submitSurveyRouting, SurveyRouting, SurveyRoutingRequest } from "@/lib/api-client";
import { useSampleAccess } from "@/lib/useSampleAccess";

const surveyStatements = [
  "I often fall into worst-case predictions, self-blame, or repeated self-doubt.",
  "I want to learn to check the evidence for my thoughts and form a more balanced view.",
  "I know what to do, but procrastination, avoidance, or low motivation makes it hard to start.",
  "I need help breaking problems into smaller steps and restoring my momentum and daily rhythm.",
  "When emotions are intense, my body becomes noticeably tense, I feel out of control, or I act impulsively.",
  "What I need most right now is concrete skills to stabilize my emotions and physical reactions.",
  "My main difficulties are related to conflict, loneliness, role changes, or boundaries.",
  "I want to improve communication, expressing my needs, or my relationship patterns.",
  "I feel confused about my life direction, values, or what I truly want.",
  "I want to understand recurring patterns and make choices that better fit my long-term values."
];

const preferences = [
  ["I want the counselor to provide structure, goals, and exercises.", "I want to set the pace and direction of the discussion myself."],
  ["I want to focus more on the present and the future.", "I also want to explore past experiences and how they shaped me."],
  ["I want gentle support first.", "I want my views to be challenged in a measured way."],
  ["I prefer practical skills and action steps.", "I prefer deeper emotional experience and self-exploration."]
];

const frameworkDisplayNames: Record<string, string> = {
  A_CBT: "Cognitive Behavioral Therapy (CBT)",
  B_BA_MI: "Behavioral Activation / Motivational Interviewing (BA / MI)",
  C_DBT: "Dialectical Behavior Therapy Skills (DBT)",
  D_IPT_SFBT: "Interpersonal Psychotherapy / Solution-Focused Brief Therapy (IPT / SFBT)",
  E_ACT_PPI: "Acceptance and Commitment Therapy / Positive Psychology (ACT / PPI)"
};

export default function SurveyPage() {
  const router = useRouter();
  const canUseSamples = useSampleAccess();
  const [safetyCleared, setSafetyCleared] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [ratings, setRatings] = useState<Record<string, string>>({});
  const [selectedPreferences, setSelectedPreferences] = useState<Record<string, string>>({});
  const [studentChoice, setStudentChoice] = useState("A_CBT");
  const [changeGoal, setChangeGoal] = useState("");
  const [loadingSample, setLoadingSample] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [sampleMessage, setSampleMessage] = useState("");
  const [submitError, setSubmitError] = useState("");
  const [routingResult, setRoutingResult] = useState<SurveyRouting | null>(null);

  useEffect(() => {
    if (window.sessionStorage.getItem("tdg-survey-safety-cleared") === "no") {
      setStudentChoice(window.sessionStorage.getItem("tdg-survey-student-choice") ?? "A_CBT");
      setSafetyCleared(true);
      return;
    }
    router.replace("/survey-intro");
  }, [router]);

  async function loadSample() {
    setLoadingSample(true);
    setSampleMessage("");
    try {
      const response = await fetch("/samples/test_inputs_survey_cbt_act_blend.json");
      if (!response.ok) throw new Error("Could not load sample answers");
      const sample = (await response.json()) as {
        test_inputs: Array<{ id: number | string; input: string }>;
      };
      const items = sample.test_inputs;
      setRatings(Object.fromEntries(items.filter((item) => typeof item.id === "number").map((item) => [String(item.id), item.input])));
      setSelectedPreferences(Object.fromEntries(items.filter((item) => String(item.id).startsWith("P")).map((item) => [String(item.id).slice(1), item.input === "1" ? "A" : "B"])));
      setChangeGoal(items.find((item) => item.id === "C1")?.input ?? "");
      setSampleMessage("CBT + ACT/PPI sample loaded.");
    } catch {
      setSampleMessage("Could not load the sample. Please try again.");
    } finally {
      setLoadingSample(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const testInputs: SurveyRoutingRequest["test_inputs"] = [];

    for (let questionId = 1; questionId <= 10; questionId += 1) {
      testInputs.push({
        id: questionId,
        input: String(formData.get(`rating-${questionId}`) ?? "")
      });
    }
    for (let preferenceId = 1; preferenceId <= 4; preferenceId += 1) {
      testInputs.push({
        id: `P${preferenceId}`,
        input: formData.get(`preference-${preferenceId}`) === "A" ? "1" : "2"
      });
    }
    testInputs.push({ id: "C1", input: String(formData.get("change-goal") ?? "") });
    testInputs.push({ id: "P5", input: studentChoice });

    const payload: SurveyRoutingRequest = {
      version: "survey_inputs_v1",
      description: "Survey responses submitted from the Wellbeing Mirror frontend.",
      test_inputs: testInputs
    };

    setSubmitting(true);
    setSubmitError("");
    try {
      const response = await submitSurveyRouting(payload);
      window.sessionStorage.setItem("tdg-counselling-survey", JSON.stringify(payload));
      setRoutingResult(response.routing);
      setSubmitted(true);
    } catch (error) {
      setSubmitError(error instanceof Error ? error.message : "Survey routing failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="relative min-h-screen overflow-hidden">
      <OceanScene tone="surface" />
      <DemoStatusPanel />
      <header className="relative z-10 mx-auto flex w-full max-w-5xl items-center justify-between px-5 pb-5 pt-16 sm:px-8">
        <Link aria-label="Back to safety check" className="inline-flex min-h-11 items-center gap-2 rounded-full border border-white/58 bg-white/46 px-4 text-sm font-semibold text-ink/70 shadow-soft backdrop-blur transition hover:bg-white/70" href="/survey-intro">
          <ArrowLeft aria-hidden="true" className="h-4 w-4" />
          <span>Back</span>
        </Link>
        <div className="flex items-center gap-2">
          <Link className="rounded-full px-4 py-3 text-sm font-semibold text-ink/55 transition hover:bg-white/45 hover:text-ink" href="/experience">
            Skip survey
          </Link>
          <LogoutLink />
        </div>
      </header>

      <section className="relative z-10 mx-auto max-w-5xl px-5 pb-16 pt-5 sm:px-8">
        {!safetyCleared ? (
          <p className="py-16 text-center text-sm text-ink/60" role="status">Checking your safety response…</p>
        ) : !submitted ? (
          <>
            <div className="mb-9 max-w-3xl">
              <p className="text-sm font-semibold text-reef">Optional survey</p>
              <h1 className="mt-3 text-balance text-4xl font-semibold leading-tight text-ink sm:text-5xl">Counselling approach fit</h1>
              <p className="mt-4 max-w-2xl text-base leading-7 text-ink/62">
                Rate how much each statement fits you right now, then share the kind of support you prefer. There are no right or wrong answers.
              </p>
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <p className="text-sm text-ink/55">Rating scale: 0 = Not at all, 4 = Very much</p>
                {canUseSamples && (
                  <button className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-reef/20 bg-white/60 px-3 text-sm font-semibold text-reef transition hover:bg-white/85 disabled:opacity-60" disabled={loadingSample} onClick={loadSample} type="button">
                    {loadingSample ? <LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> : <FlaskConical aria-hidden="true" className="h-4 w-4" />}
                    Load sample
                  </button>
                )}
                {sampleMessage && <p aria-live="polite" className="text-xs text-ink/60">{sampleMessage}</p>}
              </div>
            </div>

            <form className="space-y-8" onSubmit={handleSubmit}>
              <fieldset className="space-y-3">
                <legend className="mb-4 text-xl font-semibold text-ink">What has been on your mind?</legend>
                {surveyStatements.map((statement, index) => (
                  <div className="rounded-2xl border border-white/65 bg-white/58 p-4 shadow-soft backdrop-blur sm:p-5" key={statement}>
                    <p className="text-sm font-medium leading-6 text-ink/82">{index + 1}. {statement}</p>
                    <div aria-label={`Statement ${index + 1} rating`} className="mt-4 grid grid-cols-5 gap-2">
                      {[0, 1, 2, 3, 4].map((value) => (
                        <label className="min-w-0 cursor-pointer text-center" key={value}>
                          <input
                            checked={ratings[String(index + 1)] === String(value)}
                            className="peer sr-only"
                            name={`rating-${index + 1}`}
                            onChange={(event) => {
                              setRatings((current) => ({ ...current, [String(index + 1)]: event.target.value }));
                              setSampleMessage("");
                            }}
                            required
                            type="radio"
                            value={value}
                          />
                          <span className="flex h-11 items-center justify-center rounded-lg border border-ink/12 bg-white/55 text-sm font-semibold text-ink/65 transition hover:border-reef/40 hover:bg-white/85 peer-checked:border-reef peer-checked:bg-reef peer-checked:text-white peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-reef">
                            {value}
                          </span>
                        </label>
                      ))}
                    </div>
                  </div>
                ))}
              </fieldset>

              <fieldset className="space-y-3">
                <legend className="mb-4 text-xl font-semibold text-ink">What kind of support feels right?</legend>
                {preferences.map(([left, right], index) => (
                  <div className="rounded-2xl border border-white/65 bg-white/58 p-4 shadow-soft backdrop-blur sm:p-5" key={left}>
                    <p className="mb-4 text-sm font-medium leading-6 text-ink/82">Choose the option that feels closer to what you want.</p>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {[left, right].map((option, choiceIndex) => (
                        <label className="flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border border-ink/10 bg-white/48 p-3 text-sm leading-5 text-ink/70 transition hover:border-reef/30 hover:bg-white/75 has-[:checked]:border-reef/55 has-[:checked]:bg-reef/10" key={option}>
                          <input
                            checked={selectedPreferences[String(index + 1)] === (choiceIndex === 0 ? "A" : "B")}
                            className="mt-0.5 h-4 w-4 shrink-0 accent-[#287f88]"
                            name={`preference-${index + 1}`}
                            onChange={(event) => {
                              setSelectedPreferences((current) => ({ ...current, [String(index + 1)]: event.target.value }));
                              setSampleMessage("");
                            }}
                            required
                            type="radio"
                            value={choiceIndex === 0 ? "A" : "B"}
                          />
                          <span>{option}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                ))}
              </fieldset>

              <div className="rounded-2xl border border-white/65 bg-white/58 p-4 shadow-soft backdrop-blur sm:p-5">
                <label className="block text-xl font-semibold text-ink" htmlFor="change-goal">What is the one thing you most want to change?</label>
                <textarea className="mt-4 min-h-28 w-full rounded-xl border border-[rgba(119,165,174,0.34)] bg-white/72 p-4 text-sm leading-6 text-ink outline-none transition placeholder:text-ink/40 focus:border-reef focus:ring-4 focus:ring-reef/10" id="change-goal" name="change-goal" onChange={(event) => {
                  setChangeGoal(event.target.value);
                  setSampleMessage("");
                }} placeholder="Share as much or as little as you like. (Optional)" value={changeGoal} />
              </div>

              <div className="flex flex-col-reverse items-stretch justify-between gap-3 border-t border-ink/10 pt-5 sm:flex-row sm:items-center">
                <p className="max-w-xl text-xs leading-5 text-ink/50">Your answers are sent securely to the local SurveyAgent for routing. This is not a diagnosis.</p>
                {submitError && <p aria-live="assertive" className="text-sm font-medium text-red-800" role="alert">{submitError}</p>}
                <button className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-reef px-6 text-sm font-semibold text-white shadow-glow transition hover:-translate-y-0.5 hover:bg-[#217f89] focus:outline-none focus:ring-2 focus:ring-reef/40 focus:ring-offset-2 disabled:cursor-wait disabled:opacity-70" disabled={submitting} type="submit">
                  {submitting ? <><LoaderCircle aria-hidden="true" className="h-4 w-4 animate-spin" /> Routing…</> : <>Finish survey <ArrowRight aria-hidden="true" className="h-4 w-4" /></>}
                </button>
              </div>
            </form>
          </>
        ) : (
          <div className="glass-panel mx-auto mt-16 max-w-xl rounded-[1.75rem] p-7 text-center sm:p-10">
            <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-reef/12 text-reef">
              <Check aria-hidden="true" className="h-7 w-7" />
            </span>
            <h1 className="mt-5 text-3xl font-semibold text-ink">Thank you for sharing.</h1>
            <p className="mt-3 text-sm leading-6 text-ink/62">
              Your preferences are saved for this browser session. Continue to choose a reflection or companion mode.
            </p>
            {routingResult ? (
              <section aria-labelledby="therapy-blend-title" className="mt-7 border-t border-ink/10 pt-5 text-left">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-lg font-semibold text-ink" id="therapy-blend-title">Routing result</h2>
                  <span className="rounded-full bg-reef/10 px-3 py-1 text-xs font-semibold text-reef">therapy_blend</span>
                </div>
                {routingResult.therapy_blend?.length ? (
                  <div className="mt-4 space-y-4">
                    {routingResult.therapy_blend.map(({ framework, weight }) => (
                      <div key={framework}>
                        <div className="mb-1.5 flex items-center justify-between gap-3 text-sm">
                          <span className="font-medium leading-5 text-ink/75">{frameworkDisplayNames[framework] ?? "Therapeutic approach"}</span>
                          <span className="font-semibold text-reef">{Math.round(weight * 100)}%</span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-ink/10">
                          <div className="h-full rounded-full bg-reef" style={{ width: `${weight * 100}%` }} />
                        </div>
                      </div>
                    ))}
                  </div>
                ) : routingResult.action ? (
                  <p className="mt-4 rounded-lg bg-reef/8 px-3 py-2 text-sm font-semibold text-ink/75">Action: {routingResult.action}</p>
                ) : (
                  <p className="mt-4 text-sm text-ink/60">The SurveyAgent returned no therapy blend.</p>
                )}
                {routingResult.rationale && <p className="mt-4 text-xs leading-5 text-ink/55">{routingResult.rationale}</p>}
              </section>
            ) : (
              <p className="mt-4 text-xs leading-5 text-ink/50">The routing service returned no result.</p>
            )}
            <Link className="mt-7 inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-reef px-6 text-sm font-semibold text-white shadow-glow transition hover:bg-[#217f89]" href="/experience">
              Continue to modes <ArrowRight aria-hidden="true" className="h-4 w-4" />
            </Link>
          </div>
        )}
      </section>
    </main>
  );
}