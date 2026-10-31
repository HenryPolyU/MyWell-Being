import Link from "next/link";
import { ArrowRight, FileText, MessageCircle, Heart, Settings } from "lucide-react";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { LogoutLink } from "@/components/LogoutLink";
import { OceanScene } from "@/components/OceanScene";

const doors = [
  {
    href: "/assessment",
    title: "Start an Assessment",
    subtitle: "Choose video, voice, or text for a guided reflection.",
    icon: FileText
  },
  {
    href: "/companion",
    title: "Continue with Companion",
    subtitle: "Talk, reflect, and gently explore patterns over time.",
    icon: MessageCircle
  },
  {
    href: "/emotions",
    title: "Track Your Emotions",
    subtitle: "Log daily moods and discover patterns over time.",
    icon: Heart
  },
  {
    href: "/configuration",
    title: "Configuration",
    subtitle: "Manage your account, privacy, and signed-in devices.",
    icon: Settings
  }
];

export default function ExperiencePage() {
  return (
    <main className="relative min-h-screen overflow-hidden">
      <OceanScene tone="home" />
      <DemoStatusPanel />
      <LogoutLink className="fixed right-5 top-16 z-30" />
      <section className="mx-auto flex min-h-screen w-full max-w-6xl flex-col justify-center px-5 py-14">
        <div className="mx-auto max-w-3xl text-center">
          <p className="text-sm font-semibold text-reef">TDG Wellbeing Mirror</p>
          <h1 className="mt-5 text-balance text-5xl font-semibold leading-[1.02] tracking-normal text-ink md:text-7xl">
            A quiet mirror for understanding yourself over time.
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-balance text-lg leading-8 text-ink/62">
            Simple on the surface. Deeper patterns can emerge when you are ready.
          </p>
        </div>

        <div className="mx-auto mt-12 grid w-full max-w-4xl gap-4 md:grid-cols-2">
          {doors.map((door) => {
            const Icon = door.icon;
            return (
              <Link
                className="group relative min-h-[18rem] overflow-hidden rounded-[2rem] border border-white/58 bg-white/54 p-6 shadow-[0_30px_90px_rgba(18,70,86,0.16)] backdrop-blur-2xl transition duration-300 hover:-translate-y-1 hover:bg-white/68"
                href={door.href}
                key={door.href}
              >
                <div className="absolute inset-x-0 top-0 h-28 bg-[radial-gradient(circle_at_26%_0%,rgba(255,255,255,0.88),transparent_48%)]" />
                <div className="relative flex h-full flex-col justify-between">
                  <span className="flex h-12 w-12 items-center justify-center rounded-2xl border border-white/64 bg-white/58 text-reef shadow-soft">
                    <Icon aria-hidden="true" className="h-5 w-5" />
                  </span>
                  <div>
                    <h2 className="text-3xl font-semibold leading-tight text-ink">{door.title}</h2>
                    <p className="mt-3 text-base leading-7 text-ink/62">{door.subtitle}</p>
                    <div className="mt-6 inline-flex items-center gap-2 text-sm font-semibold text-reef">
                      Enter <ArrowRight aria-hidden="true" className="h-4 w-4 transition group-hover:translate-x-1" />
                    </div>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      </section>
    </main>
  );
}