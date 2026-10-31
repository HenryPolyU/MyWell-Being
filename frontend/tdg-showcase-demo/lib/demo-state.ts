import {
  AssessmentAnswers,
  emptyAssessmentAnswers,
  fallbackAssessmentAnswers
} from "@/data/demoAssessment";
import { CompanionMode } from "@/data/demoCompanion";
import { MirrorReport, createMirrorReport, fallbackReport } from "@/data/demoReport";

export const answerStorageKey = "tdg-mirror-assessment";
export const reportStorageKey = "tdg-mirror-report";
export const depthStorageKey = "tdg-mirror-depth";

export function clearAppBrowserStorage(): void {
  const keys = [
    answerStorageKey,
    reportStorageKey,
    depthStorageKey,
    "tdg-conversation-report",
    "tdg-last-report-kind",
    "tdg-survey-safety-cleared",
    "tdg-survey-student-choice",
    "tdg-counselling-survey"
  ];
  for (const storage of [window.localStorage, window.sessionStorage]) {
    for (const key of keys) storage.removeItem(key);
  }
}

export function blankAnswers(): AssessmentAnswers {
  return { ...emptyAssessmentAnswers };
}

export function saveAssessmentAnswers(answers: AssessmentAnswers) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(answerStorageKey, JSON.stringify(answers));
}

export function loadAssessmentAnswers(): AssessmentAnswers {
  if (typeof window === "undefined") return fallbackAssessmentAnswers;
  const stored = window.localStorage.getItem(answerStorageKey);
  if (!stored) return fallbackAssessmentAnswers;

  try {
    return normalizeAnswers(JSON.parse(stored) as AssessmentAnswers);
  } catch {
    return fallbackAssessmentAnswers;
  }
}

export function buildAndSaveReport(answers: AssessmentAnswers): MirrorReport {
  const report = createMirrorReport(answers);
  saveAssessmentAnswers(answers);
  saveReport(report);
  return report;
}

export function saveReport(report: MirrorReport) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(reportStorageKey, JSON.stringify(report));
  window.localStorage.setItem(depthStorageKey, report.suggestedDepth);
}

export function loadReport(): MirrorReport {
  if (typeof window === "undefined") return fallbackReport;
  const stored = window.localStorage.getItem(reportStorageKey);
  if (!stored) return fallbackReport;

  try {
    return JSON.parse(stored) as MirrorReport;
  } catch {
    return fallbackReport;
  }
}

export function saveDepth(depth: CompanionMode) {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(depthStorageKey, depth);
}

export function loadDepth(): CompanionMode {
  if (typeof window === "undefined") return "Shallow";
  const stored = window.localStorage.getItem(depthStorageKey);
  return stored === "Deep" ? "Deep" : "Shallow";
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
