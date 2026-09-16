"use client";

import { motion } from "framer-motion";
import { cx } from "@/lib/utils";

export function SurfaceRipples({
  pulseKey = 0,
  intensity = "soft",
  className
}: {
  pulseKey?: number;
  intensity?: "soft" | "clear";
  className?: string;
}) {
  return (
    <div className={cx("pointer-events-none absolute inset-0 overflow-hidden", className)} aria-hidden="true">
      <motion.svg
        animate={{ x: [-34, 34] }}
        className="absolute left-[-10%] top-[28%] h-48 w-[120%]"
        fill="none"
        preserveAspectRatio="none"
        transition={{ duration: 11, repeat: Infinity, repeatType: "reverse", ease: "easeInOut" }}
        viewBox="0 0 1200 190"
      >
        <path d="M0 74 C150 32 300 114 470 72 S760 38 950 80 S1120 112 1200 72" stroke="rgba(255,255,255,0.78)" strokeLinecap="round" strokeWidth="2" />
        <path d="M0 118 C160 78 310 150 500 112 S790 82 980 124 S1130 154 1200 110" stroke="rgba(47,143,153,0.24)" strokeLinecap="round" strokeWidth="2" />
        <path d="M0 150 C180 112 340 172 520 146 S820 110 1010 154 S1140 176 1200 142" stroke="rgba(255,255,255,0.42)" strokeLinecap="round" strokeWidth="1.5" />
      </motion.svg>

      <motion.div
        animate={{ scale: [0.72, 1.28], opacity: [0, intensity === "clear" ? 0.55 : 0.32, 0] }}
        className="absolute left-1/2 top-[52%] h-56 w-56 -translate-x-1/2 rounded-full border border-white/70"
        key={pulseKey}
        transition={{ duration: 1.4, ease: "easeOut" }}
      />
      <motion.div
        animate={{ scale: [0.86, 1.5], opacity: [0, intensity === "clear" ? 0.32 : 0.2, 0] }}
        className="absolute left-1/2 top-[52%] h-80 w-80 -translate-x-1/2 rounded-full border border-reef/24"
        key={`outer-${pulseKey}`}
        transition={{ duration: 1.8, delay: 0.08, ease: "easeOut" }}
      />
    </div>
  );
}
