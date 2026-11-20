"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, Download, KeyRound, LogOut, Mail, Settings, ShieldCheck, Trash2 } from "lucide-react";
import { OceanScene } from "@/components/OceanScene";
import {
  ApiError,
  changeAccountPassword,
  exportAccountData,
  fetchAccountDetails,
  logoutAllDevices,
  type AccountDetails
} from "@/lib/api-client";
import { clearAppBrowserStorage } from "@/lib/demo-state";
import { useLocale } from "@/lib/locale";

type Action = "password" | "export" | "cache" | "logout";
type Notice = { kind: "success" | "error"; text: string };

const buttonClass = "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-reef/25 bg-white/70 px-4 text-sm font-semibold text-reef transition hover:bg-white focus:outline-none focus:ring-2 focus:ring-reef/40 disabled:cursor-wait disabled:opacity-50";
const inputClass = "min-h-12 w-full rounded-xl border border-ink/15 bg-white/75 px-4 text-sm text-ink outline-none focus:border-reef focus:ring-4 focus:ring-reef/10";

export default function ConfigurationPage() {
  const { locale, setLocale } = useLocale();
  const [account, setAccount] = useState<AccountDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [pending, setPending] = useState<Action | null>(null);
  const [confirmation, setConfirmation] = useState<"cache" | "logout" | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [signedOut, setSignedOut] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setNotice(null);
    fetchAccountDetails()
      .then((result) => {
        if (active) setAccount(result);
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 401) {
          setSignedOut("Sign in to manage your account.");
        } else {
          setNotice({ kind: "error", text: error instanceof Error ? error.message : "Unable to load your account." });
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [loadAttempt]);

  function showError(error: unknown, fallback: string) {
    if (error instanceof ApiError && error.status === 401) {
      setSignedOut("Your session has ended. Please sign in again.");
    }
    setNotice({ kind: "error", text: error instanceof Error ? error.message : fallback });
  }

  function finishSignOut(message: string) {
    setAccount(null);
    setSignedOut(message);
    setNotice(null);
    try {
      clearAppBrowserStorage();
    } catch {
      setNotice({
        kind: "error",
        text: "You are signed out, but browser storage could not be cleared. Clear this site's storage in your browser settings."
      });
    }
  }

  async function handlePasswordChange(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    const currentPassword = String(fields.get("currentPassword") ?? "");
    const newPassword = String(fields.get("newPassword") ?? "");
    const confirmedPassword = String(fields.get("confirmPassword") ?? "");
    if (newPassword !== confirmedPassword) {
      setNotice({ kind: "error", text: "The new passwords do not match." });
      return;
    }
    if (Array.from(newPassword).length < 6 || Array.from(newPassword).length > 128 || !newPassword.trim()) {
      setNotice({ kind: "error", text: "New password must contain 6 to 128 characters." });
      return;
    }
    setPending("password");
    setNotice(null);
    try {
      await changeAccountPassword(currentPassword, newPassword);
      form.reset();
      finishSignOut("Password updated. All devices are signed out. Sign in with your new password.");
    } catch (error) {
      showError(error, "Unable to change password.");
    } finally {
      setPending(null);
    }
  }

  async function handleExport() {
    if (pending) return;
    setPending("export");
    setNotice(null);
    try {
      const data = await exportAccountData();
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `mywellbeing-data-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(link);
      try {
        link.click();
      } finally {
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
      setNotice({ kind: "success", text: "Your export is ready. Check your browser downloads and store the file securely." });
    } catch (error) {
      showError(error, "Unable to export your data.");
    } finally {
      setPending(null);
    }
  }

  function handleClearStorage() {
    if (pending) return;
    setNotice(null);
    setPending("cache");
    try {
      clearAppBrowserStorage();
      setConfirmation(null);
      setNotice({ kind: "success", text: "Local drafts, cached reports and demo state cleared. Your account and server records are unchanged." });
    } catch {
      setNotice({ kind: "error", text: "Browser storage could not be fully cleared. Please check your browser storage permissions and retry." });
    } finally {
      setPending(null);
    }
  }

  async function handleLogoutAll() {
    if (pending) return;
    setPending("logout");
    setNotice(null);
    try {
      await logoutAllDevices();
      finishSignOut("All devices, including this one, are signed out.");
    } catch (error) {
      showError(error, "Unable to sign out all devices.");
    } finally {
      setPending(null);
      setConfirmation(null);
    }
  }

  return (
    <main className="relative min-h-screen px-5 pb-16 pt-6 sm:px-8">
      <OceanScene tone="home" />
      <header className="mx-auto flex max-w-6xl items-center justify-between gap-4">
        <Link className={buttonClass} href="/experience">
          <ArrowLeft aria-hidden="true" className="h-4 w-4" /> Experience
        </Link>
        <span className="text-sm font-semibold text-ink/60">TDG Wellbeing Mirror</span>
      </header>

      <div className="mx-auto mt-12 max-w-6xl">
        <p className="flex items-center gap-2 text-sm font-semibold text-reef">
          <Settings aria-hidden="true" className="h-4 w-4" /> Your space, your choices
        </p>
        <h1 className="mt-3 text-4xl font-semibold tracking-tight text-ink sm:text-5xl">Configuration</h1>
        <p className="mt-4 max-w-2xl text-base leading-7 text-ink/65">
          Manage your account, protect your privacy, and choose where you stay signed in.
        </p>

        <section className="glass-panel mt-6 flex flex-wrap items-center justify-between gap-4 rounded-2xl p-5">
          <div>
            <h2 className="font-semibold text-ink">Language</h2>
            <p className="mt-1 text-sm text-ink/65">Choose the language used across the app.</p>
          </div>
          <label className="flex items-center gap-3 text-sm font-semibold text-ink" htmlFor="app-language">
            <span className="sr-only">Language</span>
            <select
              className={`${inputClass} min-h-11 w-auto`}
              id="app-language"
              onChange={(event) => setLocale(event.currentTarget.value as "en" | "zh-TW")}
              value={locale}
            >
              <option value="en">English</option>
              <option value="zh-TW">繁體中文</option>
            </select>
          </label>
        </section>

        {notice && (
          <p role={notice.kind === "error" ? "alert" : "status"} className={`mt-6 rounded-2xl border bg-white/80 px-5 py-4 text-sm leading-6 ${notice.kind === "error" ? "border-red-700/20 text-red-800" : "border-reef/25 text-reef"}`}>
            {notice.text}
          </p>
        )}

        {loading ? (
          <p role="status" className="glass-panel mt-8 rounded-2xl p-8 text-ink/65">Loading your account...</p>
        ) : signedOut ? (
          <section className="glass-panel mt-8 rounded-2xl p-8">
            <h2 className="text-xl font-semibold text-ink">{signedOut}</h2>
            <Link className={`${buttonClass} mt-6`} href="/login">Sign in</Link>
          </section>
        ) : !account ? (
          <button className={`${buttonClass} mt-6`} onClick={() => setLoadAttempt((value) => value + 1)} type="button">
            Retry loading account
          </button>
        ) : (
          <div className="mt-8 grid items-start gap-6 lg:grid-cols-[17rem_1fr]">
            <aside className="glass-panel rounded-[1.75rem] p-6">
              <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-reef/10 text-reef">
                <ShieldCheck aria-hidden="true" className="h-6 w-6" />
              </span>
              <h2 className="mt-5 text-lg font-semibold text-ink">Your account</h2>
              <p className="mt-2 break-all text-sm leading-6 text-ink/65">{account.email}</p>
              <p className="mt-3 text-xs leading-5 text-ink/55">
                Member since {new Date(account.created_at).toLocaleDateString(locale === "zh-TW" ? "zh-TW" : "en")}
              </p>
              <nav aria-label="Configuration sections" className="mt-6 flex flex-col gap-3 border-t border-ink/10 pt-5 text-sm font-semibold text-reef">
                <a className="rounded focus:outline-none focus:ring-2 focus:ring-reef/40" href="#account">Account &amp; password</a>
                <a className="rounded focus:outline-none focus:ring-2 focus:ring-reef/40" href="#privacy">Privacy &amp; data</a>
                <a className="rounded focus:outline-none focus:ring-2 focus:ring-reef/40" href="#sessions">Signed-in devices</a>
              </nav>
            </aside>

            <div className="space-y-6">
              <section className="glass-panel scroll-mt-6 rounded-[1.75rem] p-6 sm:p-8" id="account">
                <h2 className="flex items-center gap-3 text-2xl font-semibold text-ink">
                  <KeyRound aria-hidden="true" className="h-5 w-5 text-reef" /> Account &amp; password
                </h2>
                <p className="mt-4 flex items-center gap-2 text-sm font-semibold text-ink/75">
                  <Mail aria-hidden="true" className="h-4 w-4 shrink-0" /> Sign-in email
                </p>
                <p className="mt-1 break-all text-sm text-ink/65">{account.email}</p>
                <p className="mt-2 text-xs leading-5 text-ink/55">Email changes are not available in this version.</p>
                <form className="mt-6" onSubmit={handlePasswordChange}>
                  <fieldset className="space-y-4 disabled:opacity-60" disabled={pending !== null}>
                    <legend className="mb-4 text-base font-semibold text-ink">Change password</legend>
                    {[
                      { id: "currentPassword", label: "Current password", autoComplete: "current-password" },
                      { id: "newPassword", label: "New password", autoComplete: "new-password" },
                      { id: "confirmPassword", label: "Confirm new password", autoComplete: "new-password" }
                    ].map((field) => (
                      <div key={field.id}>
                        <label className="mb-2 block text-sm font-semibold text-ink/75" htmlFor={field.id}>{field.label}</label>
                        <input
                          autoComplete={field.autoComplete}
                          className={inputClass}
                          id={field.id}
                          maxLength={field.id === "currentPassword" ? 1024 : 128}
                          minLength={field.id === "currentPassword" ? 1 : 6}
                          name={field.id}
                          onInput={(event) => event.currentTarget.setCustomValidity("")}
                          onInvalid={(event) => {
                            const chinese = document.documentElement.lang === "zh-Hant";
                            if (event.currentTarget.validity.valueMissing) event.currentTarget.setCustomValidity(chinese ? "此欄位為必填。" : "This field is required.");
                            else if (event.currentTarget.validity.tooShort) event.currentTarget.setCustomValidity(chinese ? "請至少輸入 6 個字元。" : "Use at least 6 characters.");
                            else if (event.currentTarget.validity.tooLong) event.currentTarget.setCustomValidity(chinese ? "請勿超過 128 個字元。" : "Use no more than 128 characters.");
                          }}
                          required
                          type="password"
                        />
                      </div>
                    ))}
                    <p className="text-sm leading-6 text-ink/60">Use 6 to 128 characters. Changing your password signs out every device, including this one.</p>
                    <button aria-busy={pending === "password"} className={buttonClass} type="submit">
                      {pending === "password" ? "Updating password..." : "Update password"}
                    </button>
                  </fieldset>
                </form>
              </section>

              <section className="glass-panel scroll-mt-6 rounded-[1.75rem] p-6 sm:p-8" id="privacy">
                <h2 className="flex items-center gap-3 text-2xl font-semibold text-ink">
                  <ShieldCheck aria-hidden="true" className="h-5 w-5 text-reef" /> Privacy &amp; data
                </h2>
                <h3 className="mt-6 font-semibold text-ink">Take a copy of your data</h3>
                <p className="mt-2 text-sm leading-6 text-ink/65">Download your saved sessions, reports, emotions, memory items and media metadata as JSON. Original recordings, passwords and sign-in tokens are not included.</p>
                <p className="mt-2 text-sm leading-6 text-ink/65">The file contains private reflections. Store it securely.</p>
                <button aria-busy={pending === "export"} className={`${buttonClass} mt-4`} disabled={pending !== null} onClick={handleExport} type="button">
                  <Download aria-hidden="true" className="h-4 w-4" /> {pending === "export" ? "Preparing export..." : "Download my data"}
                </button>

                <div className="mt-7 border-t border-ink/10 pt-6">
                  <h3 className="font-semibold text-ink">Clear browser data</h3>
                  <p className="mt-2 text-sm leading-6 text-ink/65">Remove this app&apos;s local drafts, cached reports and demo state. Server records, downloaded files and your sign-in cookie stay unchanged. Other open tabs may still hold data.</p>
                  {confirmation === "cache" ? (
                    <div className="mt-4 rounded-xl border border-amber-700/20 bg-white/70 p-4">
                      <p className="text-sm leading-6 text-ink">Unsaved local drafts cannot be recovered. Clear them now?</p>
                      <div className="mt-3 flex flex-wrap gap-3">
                        <button className={buttonClass} disabled={pending !== null} onClick={handleClearStorage} type="button">Confirm clear</button>
                        <button className={buttonClass} disabled={pending !== null} onClick={() => setConfirmation(null)} type="button">Cancel</button>
                      </div>
                    </div>
                  ) : (
                    <button className={`${buttonClass} mt-4`} disabled={pending !== null} onClick={() => setConfirmation("cache")} type="button">
                      <Trash2 aria-hidden="true" className="h-4 w-4" /> Clear browser data
                    </button>
                  )}
                </div>
              </section>

              <section className="glass-panel scroll-mt-6 rounded-[1.75rem] p-6 sm:p-8" id="sessions">
                <h2 className="flex items-center gap-3 text-2xl font-semibold text-ink">
                  <LogOut aria-hidden="true" className="h-5 w-5 text-reef" /> Signed-in devices
                </h2>
                <p className="mt-4 text-sm leading-6 text-ink/65">Revoke every current sign-in session for your account. Each device will need to sign in again. This does not delete saved reflections or reports.</p>
                {confirmation === "logout" ? (
                  <div className="mt-4 rounded-xl border border-red-700/20 bg-white/70 p-4">
                    <p className="text-sm leading-6 text-ink">You will also be signed out here. Continue?</p>
                    <div className="mt-3 flex flex-wrap gap-3">
                      <button aria-busy={pending === "logout"} className={buttonClass} disabled={pending !== null} onClick={handleLogoutAll} type="button">
                        {pending === "logout" ? "Signing out..." : "Confirm sign out"}
                      </button>
                      <button className={buttonClass} disabled={pending !== null} onClick={() => setConfirmation(null)} type="button">Cancel</button>
                    </div>
                  </div>
                ) : (
                  <button className={`${buttonClass} mt-4`} disabled={pending !== null} onClick={() => setConfirmation("logout")} type="button">Sign out all devices</button>
                )}
              </section>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
