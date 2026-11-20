"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { OceanScene } from "@/components/OceanScene";
import { ApiError, changeAccountPassword, fetchCurrentUser, logoutUser } from "@/lib/api-client";
import { clearAppBrowserStorage } from "@/lib/demo-state";

export default function FirstPasswordChangePage() {
  const [loading, setLoading] = useState(true);
  const [pending, setPending] = useState(false);
  const [complete, setComplete] = useState(false);
  const [error, setError] = useState("");
  const [signedOut, setSignedOut] = useState(false);

  useEffect(() => {
    let active = true;
    fetchCurrentUser()
      .then(() => { if (active) setLoading(false); })
      .catch((failure: unknown) => {
        if (!active) return;
        if (failure instanceof ApiError && failure.status === 401) setSignedOut(true);
        setError(failure instanceof Error ? failure.message : "Unable to check your sign-in.");
        setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const currentPassword = String(fields.get("currentPassword") ?? "");
    const password = String(fields.get("password") ?? "");
    if (password !== fields.get("confirmation")) {
      setError("New passwords do not match.");
      return;
    }
    if (Array.from(password).length < 6 || Array.from(password).length > 128 || !password.trim()) {
      setError("New password must contain 6 to 128 characters.");
      return;
    }
    setPending(true);
    setError("");
    try {
      await changeAccountPassword(currentPassword, password);
      form.reset();
      setComplete(true);
      try {
        clearAppBrowserStorage();
      } catch {
        setError("Password updated, but browser storage could not be cleared. Clear this site's storage before continuing.");
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) setSignedOut(true);
      setError(failure instanceof Error ? failure.message : "Unable to change password. Please try again.");
    } finally {
      setPending(false);
    }
  }

  async function signOut() {
    if (pending) return;
    setPending(true);
    setError("");
    try {
      await logoutUser();
      setSignedOut(true);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to sign out.");
    } finally {
      setPending(false);
    }
  }

  const inputClass = "min-h-12 w-full rounded-xl border border-reef/30 bg-white/70 px-4 text-ink focus:outline-none focus:ring-2 focus:ring-reef/40";

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden px-5 py-12">
      <OceanScene tone="surface" />
      <section className="glass-panel relative z-10 w-full max-w-md rounded-3xl p-8">
        <h1 className="text-2xl font-semibold text-ink">{complete ? "Password updated" : "Choose your own password"}</h1>
        {error && <p role="alert" className="mt-4 text-sm leading-6 text-red-800">{error}</p>}
        {loading ? (
          <p role="status" className="mt-5 text-ink/70">Checking your sign-in...</p>
        ) : complete || signedOut ? (
          <div className="mt-5 space-y-5">
            <p role="status" className="text-sm leading-6 text-ink/70">
              {complete
                ? "All devices are signed out. Sign in again with your new password to use the platform."
                : "Sign in first. If your temporary password has expired, ask the research team for a new one."}
            </p>
            <Link className="font-semibold text-reef underline" href="/login">Continue to sign in</Link>
          </div>
        ) : (
          <>
            <p className="mt-3 text-sm leading-6 text-ink/70">
              Before using the platform, replace the temporary password supplied by the research team.
              It expires 48 hours after issuance.
            </p>
            <form className="mt-6 space-y-5" onSubmit={submit}>
              <div>
                <label className="mb-2 block text-sm font-semibold text-ink" htmlFor="currentPassword">Current / temporary password</label>
                <input autoComplete="current-password" className={inputClass} disabled={pending} id="currentPassword" maxLength={1024} name="currentPassword" onInput={(event) => event.currentTarget.setCustomValidity("")} onInvalid={(event) => {
                  if (event.currentTarget.validity.valueMissing) event.currentTarget.setCustomValidity(document.documentElement.lang === "zh-Hant" ? "此欄位為必填。" : "This field is required.");
                }} required type="password" />
              </div>
              <div>
                <label className="mb-2 block text-sm font-semibold text-ink" htmlFor="password">New password</label>
                <input autoComplete="new-password" className={inputClass} disabled={pending} id="password" maxLength={128} minLength={6} name="password" onInput={(event) => event.currentTarget.setCustomValidity("")} onInvalid={(event) => {
                  const chinese = document.documentElement.lang === "zh-Hant";
                  if (event.currentTarget.validity.valueMissing) event.currentTarget.setCustomValidity(chinese ? "此欄位為必填。" : "This field is required.");
                  else if (event.currentTarget.validity.tooShort) event.currentTarget.setCustomValidity(chinese ? "請至少輸入 6 個字元。" : "Use at least 6 characters.");
                  else if (event.currentTarget.validity.tooLong) event.currentTarget.setCustomValidity(chinese ? "請勿超過 128 個字元。" : "Use no more than 128 characters.");
                }} required type="password" />
                <p className="mt-2 text-xs text-ink/60">Use 6 to 128 characters, different from your temporary password.</p>
              </div>
              <div>
                <label className="mb-2 block text-sm font-semibold text-ink" htmlFor="confirmation">Confirm new password</label>
                <input autoComplete="new-password" className={inputClass} disabled={pending} id="confirmation" maxLength={128} minLength={6} name="confirmation" onInput={(event) => event.currentTarget.setCustomValidity("")} onInvalid={(event) => {
                  const chinese = document.documentElement.lang === "zh-Hant";
                  if (event.currentTarget.validity.valueMissing) event.currentTarget.setCustomValidity(chinese ? "此欄位為必填。" : "This field is required.");
                  else if (event.currentTarget.validity.tooShort) event.currentTarget.setCustomValidity(chinese ? "請至少輸入 6 個字元。" : "Use at least 6 characters.");
                  else if (event.currentTarget.validity.tooLong) event.currentTarget.setCustomValidity(chinese ? "請勿超過 128 個字元。" : "Use no more than 128 characters.");
                }} required type="password" />
              </div>
              <button aria-busy={pending} className="min-h-12 w-full rounded-xl bg-reef px-5 font-semibold text-white disabled:opacity-60" disabled={pending} type="submit">
                {pending ? "Please wait..." : "Change password"}
              </button>
            </form>
            <button className="mt-5 text-sm text-reef underline" disabled={pending} onClick={signOut} type="button">Sign out</button>
          </>
        )}
      </section>
    </main>
  );
}
