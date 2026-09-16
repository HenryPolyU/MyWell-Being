export type AssessmentQuestionId =
  | "situation"
  | "feeling"
  | "meaning"
  | "response"
  | "selfQuestion"
  | "freeReflection";

export type AssessmentQuestion = {
  id: AssessmentQuestionId;
  question: string;
  whisper: string;
  placeholder: string;
};

export type AssessmentAnswers = Record<AssessmentQuestionId, string>;

export const assessmentQuestions: AssessmentQuestion[] = [
  {
    id: "situation",
    question: "What happened recently?",
    whisper: "Start with one moment. No need to explain everything.",
    placeholder: "A group conversation stayed with me after the meeting ended."
  },
  {
    id: "feeling",
    question: "What did you feel in that moment?",
    whisper: "Use ordinary words. This is a mirror, not a test.",
    placeholder: "Tense, disappointed, responsible, or unsure."
  },
  {
    id: "meaning",
    question: "What did you tell yourself it meant?",
    whisper: "Notice the meaning that formed quickly.",
    placeholder: "I told myself I was carrying more than everyone else."
  },
  {
    id: "response",
    question: "How did you respond?",
    whisper: "Look at the next movement: speaking, pausing, replaying, avoiding, planning.",
    placeholder: "I became quiet and kept replaying what I should have said."
  },
  {
    id: "selfQuestion",
    question: "What would you like to understand about yourself?",
    whisper: "This question becomes the first thread of the conversation.",
    placeholder: "Why responsibility feels so personal to me."
  },
  {
    id: "freeReflection",
    question: "Optional free reflection",
    whisper: "Add anything that did not fit the structured fields.",
    placeholder: "One extra detail, uncertainty, or question you want the mirror to hold."
  }
];

export const emptyAssessmentAnswers: AssessmentAnswers = {
  situation: "",
  feeling: "",
  meaning: "",
  response: "",
  selfQuestion: "",
  freeReflection: ""
};

export const fallbackAssessmentAnswers: AssessmentAnswers = {
  situation: "A group project conversation felt tense after responsibilities were unclear.",
  feeling: "Frustrated, tense, and responsible for holding things together.",
  meaning: "I wondered whether others were not taking the work seriously.",
  response: "I became quiet, replayed the discussion, and delayed sending a message.",
  selfQuestion: "I want to understand why fairness and responsibility affect me so strongly.",
  freeReflection: "I also noticed that I wanted to be calm, but my mind kept returning to the conversation."
};

export const sampleStudentReflection: AssessmentAnswers = {
  situation:
    "During a group project meeting, two teammates had not finished their parts and the deadline felt close.",
  feeling:
    "I felt stressed, disappointed, and responsible for keeping the project together.",
  meaning:
    "I told myself that if I did not step in, the work would fall apart and people might blame me.",
  response:
    "I became quiet in the meeting, then replayed the conversation afterward and drafted a message without sending it.",
  selfQuestion:
    "I want to understand why responsibility and fairness affect me so strongly in group work.",
  freeReflection:
    "I want to respond clearly without feeling like I have to carry the whole project."
};
