"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { LogOut } from "lucide-react";
import { cx } from "@/lib/utils";
import { logoutUser } from "@/lib/api-client";

export function LogoutLink({ className }: { className?: string }) {
  const router = useRouter();
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  async function handleLogout() {
    if (isLoggingOut) return;
    setIsLoggingOut(true);
    try {
      await logoutUser();
      router.replace("/login");
    } catch {
      setIsLoggingOut(false);
    }
  }

  return (
    <button
      aria-label="Log out and return to sign in"
      aria-busy={isLoggingOut}
      className={cx(
        "inline-flex min-h-10 items-center justify-center gap-2 rounded-full border border-white/58 bg-white/48 px-4 text-sm font-semibold text-ink/70 shadow-soft backdrop-blur transition hover:bg-white/75 hover:text-ink disabled:cursor-wait disabled:opacity-70",
        className
      )}
      disabled={isLoggingOut}
      onClick={handleLogout}
      type="button"
    >
      <LogOut aria-hidden="true" className="h-4 w-4" />
      {isLoggingOut ? "Logging out..." : "Log out"}
    </button>
  );
}