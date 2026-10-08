export type CompanionMode = "Shallow" | "Deep";

export type ResourceCitation = {
  name: string;
  source_name: string;
  source_url: string;
  verified_at: string;
};

export type ChatMessage = {
  role: "user" | "companion";
  content: string;
  meta?: {
    source?: "backend" | "demo-fallback";
    groundedInLatestReport?: boolean;
    usedPatternMemory?: boolean;
    mode?: CompanionMode;
    promptIntent?: string;
    workflowStep?: {
      phase: number;
      question_number: number;
    };
    responseSections?: Record<string, string>;
    citations?: ResourceCitation[];
  };
};

export const firstCompanionMessage =
  "I’m here with you. We can stay near the surface, or look a little deeper when you are ready.";

export type CompanionPrompt = {
  label: string;
  message: string;
  intent: string;
  description: string;
};

export const suggestedCompanionPrompts: CompanionPrompt[] = [
  {
    label: "Reaction map",
    message: "Help me understand why I reacted this way.",
    intent: "reaction_map",
    description: "Event -> meaning -> response."
  },
  {
    label: "Pattern lens",
    message: "What pattern might be behind this?",
    intent: "pattern_lens",
    description: "Turn the report into a loop."
  },
  {
    label: "Deeper question",
    message: "Ask me one deeper reflection question.",
    intent: "deeper_question",
    description: "Ask one focused question."
  },
  {
    label: "Small next step",
    message: "Help me prepare a small next step.",
    intent: "small_step",
    description: "Choose one doable action."
  },
  {
    label: "Alternative view",
    message: "Show me an alternative view.",
    intent: "alternative_view",
    description: "Try another interpretation."
  }
];

export const stayLightPrompts = suggestedCompanionPrompts;

export const deeperPrompts = suggestedCompanionPrompts;

export const shallowResponses = [
  "Let us stay near the surface. What happened, what did it bring up, and what would make the next hour a little easier?",
  "A gentle next step could be separating the event from the meaning you gave it. One sentence for each is enough.",
  "We do not need to solve the whole pattern right now. Start by naming what felt most important in the moment."
];

export const deepResponses = [
  "Looking a little deeper, responsibility seems to become personal very quickly. What usually happens just before that shift?",
  "There may be a thread between wanting things to be fair and fearing that you will disappoint others if you do not hold everything together.",
  "A useful question might be: what response would be honest without making you carry the entire situation?"
];
