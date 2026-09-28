import Link from "next/link";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { LogoutLink } from "@/components/LogoutLink";
import { OceanScene } from "@/components/OceanScene";
import { AssessmentStepper } from "@/components/AssessmentStepper";

export default function AssessmentPage() {
  return (
    <main className="relative min-h-screen overflow-hidden">
      <OceanScene tone="surface" />
      <DemoStatusPanel />
      <Link className="fixed left-5 top-5 z-10 rounded-full border border-white/58 bg-white/46 px-4 py-2 text-sm font-semibold text-ink/62 shadow-soft backdrop-blur transition hover:bg-white/70" href="/experience">
        Back to modes
      </Link>
      <LogoutLink className="fixed right-5 top-16 z-30" />
      <AssessmentStepper />
    </main>
  );
}
