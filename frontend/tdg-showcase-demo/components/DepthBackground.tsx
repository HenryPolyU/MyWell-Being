"use client";

import { motion } from "framer-motion";
import { cx } from "@/lib/utils";

export type DepthTone = "home" | "surface" | "report" | "shallow" | "deep";

const toneClass: Record<DepthTone, string> = {
  home: "from-[#f8feff] via-[#cfeff4] to-[#e8f6f4]",
  surface: "from-[#fbfeff] via-[#dff7fb] to-[#eefafa]",
  report: "from-[#f7feff] via-[#d7f2f7] to-[#eaf6f4]",
  shallow: "from-[#ddffff] via-[#9ee8e3] to-[#5ec4c8]",
  deep: "from-[#1d536c] via-[#102f47] to-[#061827]"
};

export function DepthBackground({ tone }: { tone: DepthTone }) {
  const isDeep = tone === "deep";
  const isUnderwater = tone === "shallow" || tone === "deep";

  return (
    <div className={cx("absolute inset-0 bg-gradient-to-b", toneClass[tone])}>
      <motion.div
        animate={{ x: isDeep ? [-18, 24] : [0, 24, -8], opacity: isDeep ? [0.26, 0.42] : [0.42, 0.72, 0.42] }}
        className={cx(
          "absolute rounded-full blur-2xl",
          isDeep
            ? "right-[4%] top-[12%] h-[38rem] w-[38rem] bg-sky-200/18"
            : "left-[8%] top-[4%] h-80 w-80 bg-white/70"
        )}
        transition={{ duration: isDeep ? 18 : 14, repeat: Infinity, repeatType: "reverse", ease: "easeInOut" }}
      />

      {!isUnderwater && (
        <div className="absolute left-0 right-0 top-[41%] h-px bg-gradient-to-r from-transparent via-white/95 to-transparent shadow-[0_18px_54px_rgba(255,255,255,0.82)]" />
      )}

      {isDeep && (
        <motion.div
          animate={{ x: [-28, 24], rotate: [-3, 2], opacity: [0.38, 0.62] }}
          className="absolute right-[-12%] top-[9%] h-[42rem] w-[42rem] rounded-full bg-[radial-gradient(circle,rgba(207,234,246,0.28),rgba(80,132,160,0.12)_35%,transparent_66%)]"
          transition={{ duration: 20, repeat: Infinity, repeatType: "reverse", ease: "easeInOut" }}
        />
      )}
    </div>
  );
}
