"use client";

import { motion } from "framer-motion";
import { cx } from "@/lib/utils";

export function CausticLight({ depth = "surface" }: { depth?: "surface" | "shallow" | "deep" }) {
  const isDeep = depth === "deep";

  return (
    <motion.div
      animate={{ skewX: [-7, 7], x: [-18, 18], opacity: isDeep ? [0.08, 0.16] : [0.22, 0.5] }}
      className="pointer-events-none absolute -top-24 left-[-15%] h-[130vh] w-[130vw]"
      transition={{ duration: isDeep ? 20 : 13, repeat: Infinity, repeatType: "reverse", ease: "easeInOut" }}
    >
      <div
        className={cx(
          "h-full w-full",
          isDeep
            ? "bg-[conic-gradient(from_212deg_at_24%_0%,rgba(255,255,255,0.18),transparent_10deg,rgba(255,255,255,0.08)_20deg,transparent_42deg)]"
            : "bg-[conic-gradient(from_210deg_at_24%_0%,rgba(255,255,255,0.58),transparent_12deg,rgba(255,255,255,0.24)_22deg,transparent_42deg)]"
        )}
      />
    </motion.div>
  );
}
