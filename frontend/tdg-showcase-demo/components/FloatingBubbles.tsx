"use client";

import { motion } from "framer-motion";
import { cx } from "@/lib/utils";

const bubbles = [
  { left: "9%", size: 7, delay: 0, duration: 10 },
  { left: "19%", size: 12, delay: 1.8, duration: 13 },
  { left: "32%", size: 8, delay: 0.9, duration: 12 },
  { left: "48%", size: 14, delay: 2.5, duration: 15 },
  { left: "61%", size: 7, delay: 1.2, duration: 14 },
  { left: "75%", size: 11, delay: 3.2, duration: 16 },
  { left: "88%", size: 8, delay: 2.1, duration: 12 }
];

export function FloatingBubbles({
  depth = "shallow",
  className
}: {
  depth?: "shallow" | "deep";
  className?: string;
}) {
  const visible = depth === "deep" ? bubbles.slice(0, 4) : bubbles;

  return (
    <div className={cx("pointer-events-none absolute inset-0 overflow-hidden", className)} aria-hidden="true">
      {visible.map((bubble, index) => (
        <motion.span
          animate={{
            y: ["22vh", "-94vh"],
            x: [0, index % 2 ? 16 : -12],
            opacity: depth === "deep" ? [0, 0.28, 0] : [0, 0.58, 0]
          }}
          className={cx(
            "absolute bottom-[-40px] rounded-full border",
            depth === "deep" ? "border-sky-100/30 bg-sky-100/8" : "border-white/65 bg-white/18"
          )}
          initial={false}
          key={`${bubble.left}-${bubble.size}`}
          style={{ left: bubble.left, width: bubble.size, height: bubble.size }}
          transition={{
            duration: depth === "deep" ? bubble.duration + 9 : bubble.duration,
            delay: bubble.delay,
            repeat: Infinity,
            ease: "easeInOut"
          }}
        />
      ))}
    </div>
  );
}
