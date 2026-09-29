import Link from "next/link";
import { ArrowRight, ClipboardList, FastForward } from "lucide-react";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { LogoutLink } from "@/components/LogoutLink";
import { OceanScene } from "@/components/OceanScene";

export default function WelcomePage() {
  return (
    <main className="relative flex min-h-screen flex-col overflow-hidden">
      <OceanScene tone="home" />
      <DemoStatusPanel />
      <header className="relative z-10 flex items-center justify-between px-5 py-5 sm:px-8">
        <p className="text-sm font-semibold text-ink/70">TDG Wellbeing Mirror</p>
        <LogoutLink className="fixed right-5 top-16 z-30" />
      </header>

      <section className="relative z-10 mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-5 pb-16 pt-6 sm:px-8">
        <div className="max-w-3xl">
          <p className="text-sm font-semibold text-reef">Before you begin</p>
          <h1 className="mt-4 text-balance text-4xl font-semibold leading-[1.06] text-ink sm:text-5xl md:text-6xl">
            Choose how you would like to start.
          </h1>
          <p className="mt-5 max-w-2xl text-base leading-7 text-ink/65 sm:text-lg sm:leading-8">
            A short survey can help us understand what kind of support feels right for you. You can also skip it and continue anytime.
          </p>
        </div>

        <div className="mt-10 grid max-w-4xl gap-4 sm:grid-cols-2">
          <Link
            className="group flex min-h-60 flex-col justify-between rounded-[1.75rem] border border-white/65 bg-white/60 p-6 shadow-[0_24px_70px_rgba(18,70,86,0.14)] backdrop-blur-xl transition hover:-translate-y-1 hover:bg-white/75 sm:p-8"
            href="/survey-intro"
          >
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-reef text-white shadow-glow">
              <ClipboardList aria-hidden="true" className="h-5 w-5" />
            </span>
            <span>
              <span className="block text-2xl font-semibold text-ink">Take the survey</span>
              <span className="mt-2 block max-w-sm text-sm leading-6 text-ink/62">
                Share what you are looking for and what approach may feel supportive.
              </span>
              <span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-reef">
                Begin survey <ArrowRight aria-hidden="true" className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </span>
            </span>
          </Link>

          <Link
            className="group flex min-h-60 flex-col justify-between rounded-[1.75rem] border border-white/58 bg-white/38 p-6 backdrop-blur-xl transition hover:-translate-y-1 hover:bg-white/58 sm:p-8"
            href="/experience"
          >
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl border border-white/75 bg-white/70 text-reef">
              <FastForward aria-hidden="true" className="h-5 w-5" />
            </span>
            <span>
              <span className="block text-2xl font-semibold text-ink">Skip for now</span>
              <span className="mt-2 block max-w-sm text-sm leading-6 text-ink/62">
                Go straight to the reflection and companion modes.
              </span>
              <span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-reef">
                Continue <ArrowRight aria-hidden="true" className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </span>
            </span>
          </Link>
        </div>
        <p className="mt-6 max-w-4xl text-xs leading-5 text-ink/48">
          This optional survey is for reflection and support preferences. It is not a diagnosis or a substitute for professional care.
        </p>
      </section>
    </main>
  );
}