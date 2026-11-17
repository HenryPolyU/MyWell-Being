import { AssessmentAnswers } from "@/data/demoAssessment";
import { CompanionMode, ResourceCitation } from "@/data/demoCompanion";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";
const REQUEST_TIMEOUT_MS = 300000;
const MEDIA_ASSESSMENT_TIMEOUT_MS = 900000;

export type BackendSafetyStatus = {
  isRisk: boolean;
  matchedTerms: string[];
  message: string;
};

export type BackendHealth = {
  status: "ok";
  activeConversationSessions: number;
};

export type AuthUser = {
  id: string;
  email: string;
  must_change_password: boolean;
  is_admin: boolean;
};

export type AccountDetails = Omit<AuthUser, "must_change_password" | "is_admin"> & {
  created_at: string;
};

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

export type BackendSession = {
  id: string;
  sessionType?: string;
  timestamp: string;
  userReflection: string;
  assessmentAnswers: Record<string, string>;
  observableCues: Record<string, unknown>;
  assessmentReport: BackendReport | null;
  companionMessages: Array<Record<string, unknown>>;
  companionSessionReports?: Array<Record<string, unknown>>;
  safetyStatus: BackendSafetyStatus;
};

export type BackendReport = {
  overall_summary?: string;
  well_being_profile?: Array<{
    dimension?: string;
    status?: string;
    summary?: string;
    reflection_question?: string;
  }>;
  personal_resources?: string[];
  areas_worth_noticing?: string[];
  reflection_questions?: string[];
  optional_next_steps?: string[];
  limitations?: string[];
};

export type AssessmentApiResponse = {
  source: "backend";
  session: BackendSession;
  report: BackendReport;
  safety: BackendSafetyStatus;
};

export type SurveyTestInput = {
  id: number | string;
  input: string;
};

export type SurveyRoutingRequest = {
  version: string;
  description: string;
  test_inputs: SurveyTestInput[];
};

export type SurveyRouting = {
  action?: string;
  therapy_blend?: Array<{
    framework: string;
    weight: number;
  }>;
  rationale?: string;
};

export type SurveyRoutingApiResponse = {
  source: "backend";
  routing: SurveyRouting;
};

export type LatestSessionApiResponse = {
  source: "backend";
  session: BackendSession | null;
};

export type CompanionApiResponse = {
  session_id: string;
  reply: string;
  raw_response: string;
  citations?: ResourceCitation[];
  workflow_step?: {
    phase: number;
    question_number: number;
  };
};

export type ConversationStartResponse = CompanionApiResponse;

export type ConversationFinishResponse = {
  session_id: string;
  reply: string;
  raw_response: string;
  perception_result?: Record<string, unknown>;
  scores?: Record<string, number | null>;
  report?: Record<string, unknown>;
};

export type LatestConversationReportResponse = ConversationFinishResponse;

export type ReflectionTimelineItem = {
  label: string;
  type: string;
  theme: string;
  tag: string;
  state?: "complete" | "today" | "future" | string;
};

export type PatternTrackingItem = {
  label: string;
  value: number;
  note: string;
};

export type ConversationMapItem = {
  label: string;
  value: string;
};

export type CompanionSessionReport = {
  timestamp?: string;
  generatedAt?: string;
  conversationNumber: number;
  mode?: string;
  mainTopic?: string;
  todaySummary?: string;
  repeatedThread?: string;
  newToday?: string;
  possibleShift?: string;
  timeline?: ReflectionTimelineItem[];
  patternTracking?: PatternTrackingItem[];
  conversationMap?: ConversationMapItem[];
  earlierPattern?: string[];
  todaysMovement?: string[];
  nextReflectionQuestion?: string;
  smallNextStep: string;
  suggestedFollowUpPrompt?: string;
  disclaimer?: string;
  topic?: string;
  talkedAbout?: string;
  possiblePattern?: string;
  comparisonWithPrevious?: string;
  whatSeemsToBeChanging?: string;
  nextReflection?: string;
  patternTags?: string[];
};

export type CompanionSessionReportResponse = {
  source: "backend";
  report: CompanionSessionReport;
  session: BackendSession | null;
};

export type PatternMemory = {
  source?: "backend" | "demo-fallback";
  savedReflectionsCount: number;
  companionConversationCount?: number;
  repeatedTriggers: string[];
  possibleEmotionalThemes: string[];
  possibleCognitiveThemes: string[];
  possibleBehavioralThemes: string[];
  possibleGrowthDirection: string;
  mostRepeatedTheme?: string;
  currentGrowthDirection?: string;
  comparisonSummary?: {
    earlier?: string;
    today?: string;
    repeatedResponse?: string;
    possibleShift?: string;
    nextGrowthEdge?: string;
  };
  summaryText: string;
  lastUpdated: string;
  trajectory: Array<{
    label: string;
    timestamp: string;
    cue: string;
  }>;
  timeline?: Array<{
    label: string;
    timestamp: string;
    type: string;
    theme: string;
    tag: string;
    change: string;
  }>;
  trendSteps?: Array<{
    label: string;
    state: string;
  }>;
};

export async function fetchHealth(): Promise<BackendHealth> {
  return backendFetch<BackendHealth>("/health");
}

export async function loginWithPassword(email: string, password: string): Promise<AuthUser> {
  return backendFetch<AuthUser>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password })
  });
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  return backendFetch<AuthUser>("/auth/me");
}

export async function logoutUser(): Promise<void> {
  return backendFetch<void>("/auth/logout", { method: "POST" });
}

export async function fetchAccountDetails(): Promise<AccountDetails> {
  return backendFetch<AccountDetails>("/account", { cache: "no-store" });
}

export async function changeAccountPassword(currentPassword: string, newPassword: string): Promise<void> {
  return backendFetch<void>("/account/password", {
    method: "POST",
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword })
  });
}

export async function exportAccountData(): Promise<Record<string, unknown>> {
  return backendFetch<Record<string, unknown>>("/account/export", { cache: "no-store" });
}

export async function logoutAllDevices(): Promise<void> {
  return backendFetch<void>("/account/logout-all", { method: "POST" });
}

export type AdminImportRow = {
  row: number;
  email: string;
  status: "ready" | "invalid" | "duplicate" | "existing" | "created";
  message: string;
  temporary_password: string | null;
  expires_at: string | null;
};

export type AdminImportResult = { rows: AdminImportRow[]; operation_id: string | null };
export type AdminOperation = {
  id: string;
  actor_id: string;
  action: string;
  created_count: number;
  skipped_count: number;
  invalid_count: number;
  created_at: string;
};

export async function previewAdminUsers(file: File): Promise<AdminImportResult> {
  const body = new FormData();
  body.append("file", file);
  return backendFetch<AdminImportResult>("/admin/users/preview", { method: "POST", body });
}

export async function importAdminUsers(file: File): Promise<AdminImportResult> {
  const body = new FormData();
  body.append("file", file);
  return backendFetch<AdminImportResult>("/admin/users/import", { method: "POST", body });
}

export async function resetAdminParticipant(email: string): Promise<AdminImportResult> {
  return backendFetch<AdminImportResult>("/admin/users/reset", {
    method: "POST", body: JSON.stringify({ email })
  });
}

export async function fetchAdminOperations(): Promise<AdminOperation[]> {
  return backendFetch<AdminOperation[]>("/admin/users/operations", { cache: "no-store" });
}

export async function submitAssessment(answers: AssessmentAnswers): Promise<AssessmentApiResponse> {
  return backendFetch<AssessmentApiResponse>("/assessment", {
    method: "POST",
    body: JSON.stringify({ answers })
  });
}

export async function submitVideoAssessment(video: Blob, audio: Blob): Promise<AssessmentApiResponse> {
  const formData = new FormData();
  formData.append("video", video, "reflection.webm");
  formData.append("audio", audio, "reflection-audio.webm");
  return backendFetch<AssessmentApiResponse>("/assessment/video", {
    method: "POST",
    body: formData
  });
}

export async function submitVoiceAssessment(audio: Blob): Promise<AssessmentApiResponse> {
  const formData = new FormData();
  formData.append("audio", audio, "voice-reflection.webm");
  return backendFetch<AssessmentApiResponse>("/assessment/voice", {
    method: "POST",
    body: formData
  });
}

export async function submitSurveyRouting(payload: SurveyRoutingRequest): Promise<SurveyRoutingApiResponse> {
  return backendFetch<SurveyRoutingApiResponse>("/survey/routing", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export async function fetchLatestSession(): Promise<LatestSessionApiResponse> {
  return backendFetch<LatestSessionApiResponse>("/sessions/latest");
}

export async function sendCompanionMessage(
  sessionId: string,
  message: string,
  mode?: CompanionMode,
  promptIntent?: string
): Promise<CompanionApiResponse> {
  void mode;
  void promptIntent;
  return backendFetch<CompanionApiResponse>("/conversation/message", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId, text: message })
  });
}

export async function startConversation(mode: CompanionMode = "Shallow"): Promise<ConversationStartResponse> {
  return backendFetch<ConversationStartResponse>("/conversation/start", {
    method: "POST",
    body: JSON.stringify({ mode })
  });
}

export async function finishConversation(sessionId: string): Promise<ConversationFinishResponse> {
  return backendFetch<ConversationFinishResponse>("/conversation/finish", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId })
  });
}

export async function fetchLatestConversationReport(): Promise<LatestConversationReportResponse> {
  return backendFetch<LatestConversationReportResponse>("/conversation/latest-report");
}

export async function fetchPatternMemory(): Promise<PatternMemory> {
  return backendFetch<PatternMemory>("/memory/patterns");
}

async function backendFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const isMediaAssessment = path === "/assessment/video" || path === "/assessment/voice";
  const timeoutMs = isMediaAssessment ? MEDIA_ASSESSMENT_TIMEOUT_MS : REQUEST_TIMEOUT_MS;
  let timedOut = false;
  const timeout = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  try {
    const headers = new Headers(init.headers);
    if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: init.credentials ?? "include",
      headers,
      signal: controller.signal
    });

    if (!response.ok) {
      const detail = await response.json().catch(() => null) as { detail?: string } | null;
      throw new ApiError(
        typeof detail?.detail === "string" ? detail.detail : `Backend request failed: ${response.status}`,
        response.status
      );
    }

    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  } catch (error) {
    if (timedOut) {
      throw new Error(
        isMediaAssessment
          ? "Assessment timed out after 15 minutes. The backend may still be processing the recording."
          : "Request timed out after 5 minutes. The backend may still be processing your request."
      );
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}
