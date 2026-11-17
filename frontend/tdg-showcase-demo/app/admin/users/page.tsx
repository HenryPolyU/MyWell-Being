"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { OceanScene } from "@/components/OceanScene";
import {
  fetchCurrentUser, fetchAdminOperations, importAdminUsers, previewAdminUsers, resetAdminParticipant,
  type AdminImportResult, type AdminOperation, type AuthUser
} from "@/lib/api-client";

const buttonClass = "min-h-11 rounded-xl border border-reef/30 bg-white/80 px-5 py-2 font-semibold text-reef disabled:opacity-50";
const inputClass = "min-h-12 w-full rounded-xl border border-reef/30 bg-white/80 px-4 text-ink";

function csvCell(value: string): string {
  const safe = /^[=+\-@\t\r\n]/.test(value.trimStart()) ? `'${value}` : value;
  return `"${safe.replaceAll('"', '""')}"`;
}

export default function AdminUsersPage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [historyError, setHistoryError] = useState("");
  const [pending, setPending] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<AdminImportResult | null>(null);
  const [result, setResult] = useState<AdminImportResult | null>(null);
  const [operations, setOperations] = useState<AdminOperation[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [saved, setSaved] = useState(false);
  const [downloadMessage, setDownloadMessage] = useState("");

  async function loadHistory() {
    setHistoryError("");
    try {
      setOperations(await fetchAdminOperations());
    } catch (failure) {
      setHistoryError(failure instanceof Error ? failure.message : "Unable to load operation history.");
    }
  }

  useEffect(() => {
    let active = true;
    fetchCurrentUser()
      .then(async (current) => {
        if (!active) return;
        setUser(current);
        if (!current.is_admin || current.must_change_password) return;
        try {
          const history = await fetchAdminOperations();
          if (active) setOperations(history);
        } catch (failure) {
          if (active) setHistoryError(failure instanceof Error ? failure.message : "Unable to load operation history.");
        }
      })
      .catch((failure: unknown) => {
        if (active) setError(failure instanceof Error ? failure.message : "Unable to check administrator access.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const hasCredentials = result?.rows.some((row) => row.temporary_password) ?? false;
  useEffect(() => {
    if (!hasCredentials && !pending) return;
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [hasCredentials, pending]);

  async function previewFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || pending || result) return;
    setError("");
    setPreview(null);
    setConfirmed(false);
    if (file.size > 128 * 1024) {
      setError("CSV must be no larger than 128 KiB.");
      return;
    }
    setPending("Checking CSV...");
    try {
      setPreview(await previewAdminUsers(file));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to preview CSV.");
    } finally {
      setPending("");
    }
  }

  async function createUsers() {
    if (!file || !preview || !confirmed || pending || result) return;
    setError("");
    setPending("Creating accounts. This may take a minute. Keep this page open; do not submit again.");
    try {
      setResult(await importAdminUsers(file));
      setPreview(null);
      setConfirmed(false);
      await loadHistory();
    } catch (failure) {
      setError(`${failure instanceof Error ? failure.message : "Import failed."} If the connection was interrupted, accounts may already exist. Preview again before retrying; existing passwords are never overwritten.`);
      setPreview(null);
    } finally {
      setPending("");
    }
  }

  async function resetParticipant(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || result) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    setError("");
    setPending("Resetting participant credentials...");
    try {
      setResult(await resetAdminParticipant(String(fields.get("email") ?? "")));
      form.reset();
      await loadHistory();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to reset credentials.");
    } finally {
      setPending("");
    }
  }

  function download() {
    if (!result) return;
    setError("");
    try {
      const rows = [
        ["email", "temporary_password", "expires_at_utc", "status", "message"],
        ...result.rows.map((row) => [
          row.email, row.temporary_password ?? "", row.expires_at ?? "", row.status, row.message
        ])
      ];
      const blob = new Blob(["\uFEFF", rows.map((row) => row.map(csvCell).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `trial-credentials-${result.operation_id ?? "result"}.csv`;
      document.body.appendChild(link);
      try {
        link.click();
      } finally {
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
      setDownloadMessage("Download requested. Check that the CSV was saved before clearing these results.");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Unable to download. Keep this page open and retry.");
    }
  }

  const allowed = user?.is_admin && !user.must_change_password;
  const display = result ?? preview;
  const ready = preview?.rows.filter((row) => row.status === "ready").length ?? 0;

  return (
    <main className="relative min-h-screen px-5 py-10">
      <OceanScene tone="home" />
      <div className="relative z-10 mx-auto max-w-5xl space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-3xl font-semibold text-ink">Trial account administration</h1>
          {hasCredentials || pending ? (
            <button className={buttonClass} disabled type="button">Clear results before leaving</button>
          ) : (
            <Link className={buttonClass} href="/configuration">Account settings / sign out</Link>
          )}
        </header>
        {error && <p role="alert" className="rounded-xl bg-white p-4 text-red-800">{error}</p>}
        {loading ? <p role="status">Checking administrator access...</p> : !allowed ? (
          <section className="glass-panel rounded-2xl p-6">
            <p>Administrator access and a completed password change are required.</p>
            <Link className="mt-4 inline-block text-reef underline" href={user?.must_change_password ? "/change-password" : "/login"}>
              {user?.must_change_password ? "Change your temporary password" : "Go to sign in"}
            </Link>
          </section>
        ) : (
          <>
            <p className="text-sm text-ink/70">Signed in as {user.email}. Import up to 500 participants per file. New accounts never receive administrator permissions.</p>
            <section className="glass-panel space-y-4 rounded-2xl p-6">
              <h2 className="text-xl font-semibold text-ink">1. Upload and review CSV</h2>
              <p className="text-sm text-ink/70">Save as UTF-8 CSV with exactly one column named <code>email</code>. Invalid, repeated and existing accounts will be skipped.</p>
              <pre className="rounded-xl bg-white/60 p-4 text-sm">{"email\nparticipant001@example.edu\nparticipant002@example.edu"}</pre>
              <form className="flex flex-wrap items-center gap-4" onSubmit={previewFile}>
                <label className="text-sm font-semibold">
                  Participant CSV
                  <input accept=".csv,text/csv" className="mt-2 block max-w-full" disabled={!!pending || !!result} onChange={(event) => {
                    setFile(event.target.files?.[0] ?? null);
                    setPreview(null);
                    setConfirmed(false);
                    setError("");
                  }} required type="file" />
                </label>
                <button className={buttonClass} disabled={!file || !!pending || !!result} type="submit">Preview CSV</button>
              </form>
            </section>
            {pending && <p aria-live="polite" role="status">{pending}</p>}
            {display && (
              <section className="glass-panel space-y-4 rounded-2xl p-6">
                <h2 className="text-xl font-semibold text-ink">{result ? "Account operation result" : "2. Confirm import"}</h2>
                <p className="text-sm">
                  {display.rows.length} rows; {display.rows.filter((row) => row.status === "created").length} created / reset; {ready} ready;{" "}
                  {display.rows.filter((row) => row.status === "existing" || row.status === "duplicate").length} skipped;{" "}
                  {display.rows.filter((row) => row.status === "invalid").length} invalid.
                </p>
                <div className="max-h-80 overflow-auto rounded-xl bg-white/60">
                  <table className="w-full text-left text-sm">
                    <thead><tr><th className="p-3">Row</th><th className="p-3">Email</th><th className="p-3">Status</th><th className="p-3">Details</th></tr></thead>
                    <tbody>{display.rows.map((row) => (
                      <tr className="border-t border-ink/10" key={row.row}>
                        <td className="p-3">{row.row}</td><td className="break-all p-3">{row.email}</td>
                        <td className="p-3">{row.status}</td><td className="p-3">{row.message}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
                {preview && !result && (
                  <>
                    <label className="flex gap-3 text-sm">
                      <input checked={confirmed} disabled={!!pending} onChange={(event) => setConfirmed(event.target.checked)} type="checkbox" />
                      I am authorized to create these accounts and will privately deliver the passwords within 48 hours.
                    </label>
                    <button className={buttonClass} disabled={!ready || !confirmed || !!pending} onClick={createUsers} type="button">Create {ready} accounts</button>
                  </>
                )}
                {result && (
                  <>
                    <p className="text-sm font-semibold text-red-800">Download now. Passwords are available only in this page&apos;s memory and cannot be retrieved after leaving or refreshing. Protect the file, deliver each password privately, then delete it. Never share the whole CSV with participants.</p>
                    <p className="text-sm text-ink/70">A protective leading apostrophe in formula-like email cells is not part of the email address. Generated passwords need no such prefix.</p>
                    <button className={buttonClass} onClick={download} type="button">Download result CSV</button>
                    {downloadMessage && <p role="status" className="text-sm">{downloadMessage}</p>}
                    <label className="flex gap-3 text-sm">
                      <input checked={saved} onChange={(event) => setSaved(event.target.checked)} type="checkbox" />
                      I have saved any required passwords and understand they cannot be downloaded again after clearing.
                    </label>
                    <button className={buttonClass} disabled={!saved || !!pending} onClick={() => {
                      setResult(null); setSaved(false); setDownloadMessage(""); setPreview(null); setConfirmed(false);
                    }} type="button">Clear sensitive results</button>
                  </>
                )}
              </section>
            )}
            <section className="glass-panel space-y-4 rounded-2xl p-6">
              <h2 className="text-xl font-semibold text-ink">Reset a participant&apos;s password</h2>
              <p className="text-sm text-ink/70">For expired or lost credentials. This signs out all of that participant&apos;s devices but preserves their records. Administrator accounts cannot be reset here.</p>
              <form className="space-y-4" onSubmit={resetParticipant}>
                <label className="block text-sm font-semibold">
                  Participant email
                  <input autoComplete="off" className={`${inputClass} mt-2`} disabled={!!pending || !!result} name="email" required type="email" />
                </label>
                <label className="flex gap-3 text-sm">
                  <input disabled={!!pending || !!result} required type="checkbox" />
                  I verified the participant&apos;s identity and confirm revoking their existing password and sessions.
                </label>
                <button className={buttonClass} disabled={!!pending || !!result} type="submit">Reset participant password</button>
              </form>
            </section>
            <section className="glass-panel space-y-3 rounded-2xl p-6">
              <h2 className="text-xl font-semibold text-ink">Recent operations</h2>
              <p className="text-sm text-ink/70">Latest 20 operations, across administrators. Audit records contain counts, actor ID and timestamps, never passwords.</p>
              {historyError && <p role="alert" className="text-red-800">{historyError}</p>}
              <button className={buttonClass} disabled={!!pending} onClick={loadHistory} type="button">Refresh history</button>
              <ul className="space-y-2 text-sm">{operations.map((operation) => (
                <li className="break-all" key={operation.id}>
                  {new Date(operation.created_at).toLocaleString()} — {operation.action}: {operation.created_count} created, {operation.skipped_count} skipped, {operation.invalid_count} invalid. Actor: {operation.actor_id}. Reference: {operation.id}
                </li>
              ))}</ul>
            </section>
          </>
        )}
      </div>
    </main>
  );
}
