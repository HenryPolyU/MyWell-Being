"use client";

import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { cx } from "@/lib/utils";

export function MirrorPanel({
  children,
  className,
  clarity = 0.78,
  emerging = false,
  tone = "light"
}: {
  children: ReactNode;
  className?: string;
  clarity?: number;
  emerging?: boolean;
  tone?: "light" | "deep";
}) {
  const deep = tone === "deep";

  return (
    <motion.div
      animate={{ opacity: 1, y: 0, filter: `saturate(${clarity + 0.35})` }}
      className={cx(
        "relative overflow-hidden rounded-[2rem] border p-6 backdrop-blur-2xl md:p-8",
        deep
          ? "border-sky-200/20 bg-[#09243a]/86 text-sky-50 shadow-[0_30px_100px_rgba(0,10,24,0.42)]"
          : "border-white/55 bg-white/65 shadow-[0_30px_90px_rgba(17,67,83,0.18)]",
        className
      )}
      initial={emerging ? { opacity: 0, y: 44, filter: "blur(8px)" } : { opacity: 0, y: 18 }}
      transition={{ duration: emerging ? 0.75 : 0.45, ease: "easeOut" }}
    >
      <div className={cx("pointer-events-none absolute inset-x-8 top-0 h-px bg-gradient-to-r from-transparent to-transparent", deep ? "via-sky-100/34" : "via-white/90")} />
      <div className={cx("pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full blur-3xl", deep ? "bg-sky-200/10" : "bg-white/30")} />
      <div className={cx("pointer-events-none absolute inset-0", deep ? "bg-[radial-gradient(circle_at_50%_0%,rgba(105,178,210,0.14),transparent_42%)]" : "bg-[radial-gradient(circle_at_50%_0%,rgba(255,255,255,0.42),transparent_42%)]")} />
      <div className="relative">{children}</div>
    </motion.div>
  );
}
