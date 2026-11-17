"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, ArrowRight, Eye, EyeOff, LockKeyhole, Mail } from "lucide-react";
import { DemoStatusPanel } from "@/components/DemoStatusPanel";
import { OceanScene } from "@/components/OceanScene";
import { fetchCurrentUser, loginWithPassword } from "@/lib/api-client";

export default function LoginPage() {
  const router = useRouter();
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [loginError, setLoginError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting) return;

    const formData = new FormData(event.currentTarget);
    const email = String(formData.get("email") ?? "").trim();
    const password = String(formData.get("password") ?? "");

    setIsSubmitting(true);
    setLoginError(null);
    try {
      const loggedInUser = await loginWithPassword(email, password);
      const currentUser = await fetchCurrentUser();
      if (currentUser.id !== loggedInUser.id) {
        throw new Error("Could not verify the signed-in account.");
      }
      router.replace(currentUser.must_change_password ? "/change-password" : currentUser.is_admin ? "/admin/users" : "/welcome");
    } catch (error) {
      setLoginError(error instanceof Error ? error.message : "Unable to sign in. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="relative flex min-h-screen flex-col overflow-hidden">
      <OceanScene tone="surface" />
      <DemoStatusPanel />
      <header className="relative z-10 flex items-center justify-between px-5 py-5 sm:px-8">
          <Link
            aria-label="Back to the Wellbeing Mirror experience"
          className="inline-flex min-h-11 items-center gap-2 rounded-full border border-white/58 bg-white/46 px-4 text-sm font-semibold text-ink/70 shadow-soft backdrop-blur transition hover:bg-white/70"
            href="/experience"
        >
          <ArrowLeft aria-hidden="true" className="h-4 w-4" />
            <span>Experience</span>
        </Link>
        <p className="absolute left-1/2 -translate-x-1/2 text-sm font-semibold text-ink/70">TDG Wellbeing Mirror</p>
      </header>

      <section className="relative z-10 mx-auto grid w-full max-w-6xl flex-1 items-center gap-10 px-5 pb-12 pt-5 md:grid-cols-[1fr_0.82fr] md:gap-16 md:px-8 md:pb-20">
        <div className="mx-auto w-full max-w-xl md:mx-0">
          <p className="text-sm font-semibold text-reef">A space to return to</p>
          <h1 className="mt-4 text-balance text-4xl font-semibold leading-[1.06] text-ink sm:text-5xl md:text-6xl">
            Pick up where your reflection left off.
          </h1>
          <p className="mt-5 max-w-lg text-base leading-7 text-ink/65 sm:text-lg sm:leading-8">
            Sign in to continue exploring your thoughts, at your own pace.
          </p>
          <div className="mt-8 hidden items-center gap-3 text-sm text-ink/60 md:flex">
            <span className="flex h-10 w-10 items-center justify-center rounded-full border border-white/70 bg-white/50 text-reef shadow-soft">
              <LockKeyhole aria-hidden="true" className="h-4 w-4" />
            </span>
            <span>Your personal reflection space</span>
          </div>
        </div>

        <div className="glass-panel mx-auto w-full max-w-md rounded-[1.75rem] p-6 sm:p-9">
          <div>
            <h2 className="text-2xl font-semibold text-ink">Welcome back</h2>
            <p className="mt-2 text-sm leading-6 text-ink/60">Enter your details to sign in.</p>
          </div>

          <form className="mt-7 space-y-5" onSubmit={handleSubmit}>
            <div>
              <label className="mb-2 block text-sm font-semibold text-ink/80" htmlFor="email">
                Email address
              </label>
              <div className="relative">
                <Mail aria-hidden="true" className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ink/40" />
                <input
                  autoComplete="email"
                  className="min-h-12 w-full rounded-xl border border-[rgba(119,165,174,0.34)] bg-white/72 pl-11 pr-4 text-sm text-ink outline-none transition placeholder:text-ink/38 focus:border-reef focus:ring-4 focus:ring-reef/10"
                  id="email"
                  name="email"
                  placeholder="you@example.com"
                  required
                  type="email"
                />
              </div>
            </div>

            <div>
              <label className="mb-2 block text-sm font-semibold text-ink/80" htmlFor="password">
                Password
              </label>
              <div className="relative">
                <LockKeyhole aria-hidden="true" className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ink/40" />
                <input
                  autoComplete="current-password"
                  className="min-h-12 w-full rounded-xl border border-[rgba(119,165,174,0.34)] bg-white/72 pl-11 pr-12 text-sm text-ink outline-none transition placeholder:text-ink/38 focus:border-reef focus:ring-4 focus:ring-reef/10"
                  id="password"
                  name="password"
                  placeholder="Enter your password"
                  required
                  type={passwordVisible ? "text" : "password"}
                />
                <button
                  aria-label={passwordVisible ? "Hide password" : "Show password"}
                  aria-pressed={passwordVisible}
                  className="absolute right-2 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-lg text-ink/50 transition hover:bg-reef/10 hover:text-reef focus:outline-none focus:ring-2 focus:ring-reef/35"
                  onClick={() => setPasswordVisible((visible) => !visible)}
                  title={passwordVisible ? "Hide password" : "Show password"}
                  type="button"
                >
                  {passwordVisible ? <EyeOff aria-hidden="true" className="h-4 w-4" /> : <Eye aria-hidden="true" className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button aria-busy={isSubmitting} className="group inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-reef px-5 text-sm font-semibold text-white shadow-glow transition hover:-translate-y-0.5 hover:bg-[#217f89] focus:outline-none focus:ring-2 focus:ring-reef/40 focus:ring-offset-2 disabled:cursor-wait disabled:opacity-70" disabled={isSubmitting} type="submit">
              {isSubmitting ? "Signing in..." : "Sign in"}
              {!isSubmitting && <ArrowRight aria-hidden="true" className="h-4 w-4 transition-transform group-hover:translate-x-1" />}
            </button>
            {loginError && (
              <p aria-live="polite" className="rounded-xl border border-red-700/15 bg-white/55 px-4 py-3 text-sm leading-6 text-red-800">
                {loginError}
              </p>
            )}
          </form>

          <p className="mt-6 border-t border-ink/10 pt-5 text-center text-sm text-ink/60">
            Trial accounts are issued by the research team. Use your temporary password to sign in, then choose your own password.{" "}
            <Link className="font-semibold text-reef underline decoration-reef/30 underline-offset-4 transition hover:decoration-reef" href="/experience">
              Explore the experience
            </Link>
          </p>
        </div>
      </section>
    </main>
  );
}