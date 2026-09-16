import { AssessmentAnswers, fallbackAssessmentAnswers } from "@/data/demoAssessment";

export type MirrorReport = {
  status?: "ok" | "safety_paused";
  heard: string;
  repeating: string;
  nextStep: string;
  uncertainty: string;
  suggestedDepth: "Shallow" | "Deep";
  summary: string;
  observableCues?: string[];
  perceptionSummary?: string;
  possibleEmotionalPatterns?: string[];
  possibleCognitivePatterns?: string[];
  possibleBehavioralPatterns?: string[];
  reflectionQuestions?: string[];
  supportiveFeedback?: string;
  disclaimer?: string;
};

export const fallbackReport: MirrorReport = {
  status: "ok",
  heard:
    "You described a shared-responsibility moment that stayed with you after it ended. The strongest cues were pressure, fairness, and replaying the conversation afterward.",
  repeating:
    "Responsibility may be becoming personal very quickly, especially when roles feel unclear or effort feels uneven.",
  nextStep:
    "Continue with the companion and begin near the surface. When you feel ready, look a little deeper at what responsibility means to you.",
  uncertainty:
    "This is a reflection-based interpretation, not a diagnosis. Treat it as a starting point for self-awareness.",
  suggestedDepth: "Deep",
  summary: "A possible thread: responsibility, fairness, quiet pressure, then replaying the moment.",
  observableCues: [
    "group work or shared responsibility context",
    "fairness, conflict, or frustration language"
  ],
  possibleEmotionalPatterns: ["frustration or tension in shared-responsibility situations"],
  possibleCognitivePatterns: ["quickly noticing responsibility, fairness, or respect cues"],
  possibleBehavioralPatterns: ["replaying the event or preparing to defend your position"],
  reflectionQuestions: [
    "What part of the situation felt most important to you at the time?",
    "What interpretation did you notice yourself making?"
  ],
  supportiveFeedback:
    "Treat this as a mirror for reflection, not as a label or final answer.",
  disclaimer:
    "This is a local non-clinical self-awareness demo, not medical, counseling, or crisis support."
};

export function createMirrorReport(answers: AssessmentAnswers): MirrorReport {
  const normalized = normalizeAnswers(answers);
  const combined = Object.values(normalized).join(" ").toLowerCase();
  const hasResponsibility = includesAny(combined, ["responsibility", "responsible", "group", "team", "fair", "meeting"]);
  const hasPressure = includesAny(combined, ["pressure", "deadline", "exam", "grade", "behind", "perfect"]);
  const hasBelonging = includesAny(combined, ["belong", "new", "lost", "alone", "fit in", "uncertain"]);
  const hasReplay = includesAny(combined, ["replay", "quiet", "silent", "avoid", "delayed", "withdraw"]);

  let heard = `You described: ${normalized.situation}`;
  if (hasResponsibility) {
    heard =
      "You described a moment where responsibility and fairness felt close to the surface. The situation seems to have stayed with you after it ended.";
  } else if (hasBelonging) {
    heard =
      "You described a moment of uncertainty and belonging. The reflection suggests you were trying to understand where you fit.";
  } else if (hasPressure) {
    heard =
      "You described pressure around expectations. The moment seems to have carried more meaning than the task itself.";
  }

  let repeating = "A possible pattern is moving quickly from an event to a larger meaning about yourself or others.";
  if (hasResponsibility) {
    repeating = "Responsibility may be becoming personal quickly, especially when roles feel unclear or effort feels uneven.";
  } else if (hasBelonging) {
    repeating = "Belonging may be becoming a quiet question beneath ordinary moments.";
  } else if (hasPressure) {
    repeating = "Expectations may be turning into pressure before you have enough space to choose your response.";
  }

  if (hasReplay) {
    repeating += " Replaying the moment afterward may be one way your mind tries to regain control.";
  }

  const suggestedDepth: MirrorReport["suggestedDepth"] = hasResponsibility || hasPressure || hasReplay ? "Deep" : "Shallow";

  return {
    status: "ok",
    heard,
    repeating,
    nextStep:
      suggestedDepth === "Deep"
        ? "Begin with the companion near the surface, then look a little deeper when you feel ready."
        : "Stay near the surface with the companion and choose one small, kind next step.",
    uncertainty:
      "This is a reflection-based interpretation, not a diagnosis. Treat it as a starting point for self-awareness.",
    suggestedDepth,
    summary: `A possible thread: ${normalized.feeling} -> ${normalized.meaning} -> ${normalized.response}`,
    observableCues: [
      hasResponsibility ? "group work or shared responsibility context" : "",
      hasPressure ? "academic workload or performance context" : "",
      hasBelonging ? "transition, belonging, or uncertainty language" : "",
      hasReplay ? "avoidance, delay, or withdrawal language" : ""
    ].filter(Boolean),
    possibleEmotionalPatterns: [hasPressure ? "pressure around performance or workload" : "mixed or unclear emotional tone"],
    possibleCognitivePatterns: [hasResponsibility ? "wondering whether effort or care is uneven" : "noticing the meaning attached to the event"],
    possibleBehavioralPatterns: [hasReplay ? "replaying the event afterward" : "pausing to reflect before deciding what to do next"],
    reflectionQuestions: [
      "What part of the situation felt most important?",
      "What is one alternative interpretation that is possible but not forced?"
    ],
    supportiveFeedback:
      "Treat this as a mirror for reflection, not as a label or final answer.",
    disclaimer:
      "This is a local non-clinical self-awareness demo, not medical, counseling, or crisis support."
  };
}

function normalizeAnswers(answers: AssessmentAnswers): AssessmentAnswers {
  return {
    situation: answers.situation?.trim() || fallbackAssessmentAnswers.situation,
    feeling: answers.feeling?.trim() || fallbackAssessmentAnswers.feeling,
    meaning: answers.meaning?.trim() || fallbackAssessmentAnswers.meaning,
    response: answers.response?.trim() || fallbackAssessmentAnswers.response,
    selfQuestion: answers.selfQuestion?.trim() || fallbackAssessmentAnswers.selfQuestion,
    freeReflection: answers.freeReflection?.trim() || fallbackAssessmentAnswers.freeReflection
  };
}

function includesAny(text: string, keywords: string[]) {
  return keywords.some((keyword) => text.includes(keyword));
}
