"use client";

import type { ReactNode } from "react";
import { CausticLight } from "@/components/CausticLight";
import { DepthBackground, DepthTone } from "@/components/DepthBackground";
import { FloatingBubbles } from "@/components/FloatingBubbles";
import { SurfaceRipples } from "@/components/SurfaceRipples";

export function OceanScene({
  tone,
  rippleKey = 0,
  children
}: {
  tone: DepthTone;
  rippleKey?: number;
  children?: ReactNode;
}) {
  const underwater = tone === "shallow" || tone === "deep";
  const deep = tone === "deep";

  return (
    <div className="fixed inset-0 -z-10 overflow-hidden" aria-hidden="true">
      <DepthBackground tone={tone} />
      {tone === "home" && <HomeShoreLayer />}
      {(tone === "surface" || tone === "report") && <AssessmentSurfaceBand />}
      {tone === "shallow" && <ShallowWaterLayer />}
      {tone === "deep" && <DeepWaterLayer />}
      {(tone === "home" || tone === "surface" || tone === "report") && (
        <SurfaceRipples intensity={tone === "surface" ? "clear" : "soft"} pulseKey={rippleKey} />
      )}
      {(tone === "surface" || tone === "report" || tone === "shallow" || tone === "deep") && (
        <CausticLight depth={deep ? "deep" : underwater ? "shallow" : "surface"} />
      )}
      {underwater && <FloatingBubbles depth={deep ? "deep" : "shallow"} />}
      <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.11)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.07)_1px,transparent_1px)] bg-[size:120px_120px] opacity-20 ocean-mask" />
      {children}
    </div>
  );
}

function HomeShoreLayer() {
  return (
    <div className="absolute inset-0" aria-hidden="true">
      <div className="absolute inset-x-0 top-[37%] h-px bg-gradient-to-r from-transparent via-white to-transparent shadow-[0_0_36px_rgba(255,255,255,0.95)]" />
      <div className="absolute left-1/2 top-[28%] h-28 w-28 -translate-x-1/2 rounded-full bg-[radial-gradient(circle,rgba(255,244,190,0.78),rgba(255,236,165,0.32)_42%,transparent_70%)] blur-sm" />
      <svg className="ocean-wave-drift absolute left-[-8%] top-[42%] h-44 w-[116%]" fill="none" preserveAspectRatio="none" viewBox="0 0 1200 180">
        <path d="M0 42 C140 14 260 70 410 38 C560 6 720 74 870 42 C1010 14 1100 58 1200 38" stroke="rgba(255,255,255,0.86)" strokeWidth="3" />
        <path d="M0 82 C160 48 280 104 450 76 C620 46 760 112 930 82 C1060 58 1140 104 1200 76" stroke="rgba(32,128,145,0.28)" strokeWidth="2" />
        <path d="M0 124 C130 94 320 142 500 118 C700 90 850 148 1040 122 C1120 110 1160 118 1200 112" stroke="rgba(255,255,255,0.58)" strokeWidth="2" />
      </svg>
      <div className="absolute inset-x-0 bottom-0 h-[38%] bg-[linear-gradient(180deg,rgba(109,199,202,0.18),rgba(255,255,255,0.08)_46%,rgba(224,246,239,0.44))]" />
    </div>
  );
}

function AssessmentSurfaceBand() {
  return (
    <div className="absolute inset-0" aria-hidden="true">
      <div className="absolute inset-x-0 top-[20%] h-24 bg-[linear-gradient(180deg,transparent,rgba(255,255,255,0.72)_45%,rgba(91,194,202,0.20)_52%,transparent)]" />
      <svg className="ocean-wave-drift-slow absolute left-[-6%] top-[20%] h-32 w-[112%]" fill="none" preserveAspectRatio="none" viewBox="0 0 1200 120">
        <path d="M0 44 C120 18 260 66 410 42 C580 16 720 68 900 42 C1030 24 1110 58 1200 38" stroke="rgba(255,255,255,0.95)" strokeLinecap="round" strokeWidth="4" />
        <path d="M0 78 C160 48 330 104 500 74 C680 42 840 104 1000 76 C1100 58 1160 82 1200 70" stroke="rgba(39,145,160,0.34)" strokeLinecap="round" strokeWidth="2.5" />
      </svg>
      <div className="absolute inset-x-0 top-[26%] h-[38%] bg-[radial-gradient(ellipse_at_center,rgba(255,255,255,0.48),transparent_62%)]" />
    </div>
  );
}

function ShallowWaterLayer() {
  return (
    <div className="absolute inset-0" aria-hidden="true">
      <div className="ocean-rays absolute -top-32 left-[-10%] h-[90vh] w-[130vw] bg-[conic-gradient(from_206deg_at_30%_0%,rgba(255,255,255,0.42),transparent_9deg,rgba(255,255,255,0.18)_17deg,transparent_34deg,rgba(255,255,255,0.22)_45deg,transparent_60deg)] opacity-70" />
      <div className="absolute inset-x-0 top-0 h-20 bg-[linear-gradient(180deg,rgba(255,255,255,0.78),rgba(255,255,255,0.18),transparent)]" />
      <svg className="ocean-wave-drift absolute left-[-8%] top-[4%] h-20 w-[116%]" fill="none" preserveAspectRatio="none" viewBox="0 0 1200 80">
        <path d="M0 26 C160 4 280 48 450 26 C620 6 760 48 940 26 C1050 14 1130 38 1200 24" stroke="rgba(255,255,255,0.72)" strokeWidth="3" />
      </svg>
    </div>
  );
}

function DeepWaterLayer() {
  return (
    <div className="absolute inset-0" aria-hidden="true">
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_18%,rgba(110,187,220,0.24),transparent_42%),linear-gradient(180deg,rgba(5,20,35,0.04),rgba(2,8,18,0.50))]" />
      <div className="ocean-spotlight absolute left-1/2 top-[-8%] h-[82vh] w-[38vw] min-w-[18rem] -translate-x-1/2 bg-[linear-gradient(180deg,rgba(188,226,242,0.26),rgba(85,148,178,0.10)_36%,transparent_78%)] opacity-70" />
      <div className="absolute inset-x-0 bottom-0 h-[42%] bg-[linear-gradient(180deg,transparent,rgba(0,7,17,0.54))]" />
    </div>
  );
}
