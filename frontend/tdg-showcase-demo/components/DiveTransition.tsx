"use client";

import { AnimatePresence, motion } from "framer-motion";

export function DiveTransition({ active }: { active: boolean }) {
  return (
    <AnimatePresence>
      {active && (
        <motion.div
          animate={{ opacity: [0, 0.5, 0], y: ["-18%", "18%"] }}
          className="pointer-events-none fixed inset-0 z-20 bg-[linear-gradient(180deg,transparent,rgba(255,255,255,0.28),rgba(13,60,82,0.34),transparent)]"
          exit={{ opacity: 0 }}
          initial={{ opacity: 0 }}
          transition={{ duration: 1.3, ease: "easeInOut" }}
        />
      )}
    </AnimatePresence>
  );
}
