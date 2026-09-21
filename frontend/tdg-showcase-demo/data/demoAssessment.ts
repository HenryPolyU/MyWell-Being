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
    "During a group project meeting last week, two teammates had not finished their parts and the deadline was four days away. I ended up reorganizing the task list, taking one unfinished section, and checking the shared document several times that night. This has happened twice this semester when deadlines get close.",
  feeling:
    "I felt tense, disappointed, and responsible for keeping the project together. My shoulders were tight, my stomach felt unsettled, and I noticed my thoughts speeding up. The stress was strongest in the evening, and for the next two nights I took longer to fall asleep because I kept reviewing what still needed to be done.",
  meaning:
    "I told myself that if I did not step in, the work would fall apart and people might blame me. Part of me equated being a good teammate with preventing every problem, so asking others to take responsibility felt risky. At the same time, I know the project was not entirely mine and that my prediction about being blamed was not certain.",
  response:
    "I became quiet in the meeting instead of saying that the workload felt uneven. Afterward I replayed the conversation, checked the document repeatedly, and drafted a message without sending it. I eventually took a short walk, wrote down the three tasks that were actually urgent, and sent a clear message asking each person to confirm one deadline. That helped me focus, although I still felt uneasy afterward.",
  selfQuestion:
    "I want to understand why responsibility and fairness affect me so strongly in group work, why I avoid speaking up until I am overloaded, and how to tell the difference between being helpful and taking over. I also want to learn how to recover after a stressful deadline instead of carrying the tension into my sleep and the next day.",
  freeReflection:
    "This pattern affects my concentration: I can focus on the assignment, but I lose focus when I start monitoring everyone else's progress. My energy is usually okay in the morning and lower after a night of worry. I sleep about seven hours when deadlines are normal, but closer to five or six during deadline weeks. A recent exception was a team meeting where I stated my concern early; the conversation stayed calm, the workload became clearer, and I left feeling more balanced. I want to practice that earlier, direct response without feeling like I have to carry the whole project."
};
