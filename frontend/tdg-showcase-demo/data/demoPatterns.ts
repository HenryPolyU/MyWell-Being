export type PatternFragment = {
  label: string;
  tone: "surface" | "middle" | "deep";
};

export const patternFragments: PatternFragment[] = [
  { label: "responsibility", tone: "surface" },
  { label: "fear of disappointing others", tone: "middle" },
  { label: "replaying conversations afterward", tone: "deep" },
  { label: "wanting roles to be clear", tone: "middle" },
  { label: "holding pressure quietly", tone: "deep" }
];

export const patternSentence =
  "Across your recent reflections, responsibility and fear of disappointing others seem to appear together.";

export const nextReflection =
  "When pressure appears this week, notice whether the concern is about performance, belonging, or control.";
