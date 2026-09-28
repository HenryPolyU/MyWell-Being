import Link from "next/link";
import { LogOut } from "lucide-react";
import { cx } from "@/lib/utils";

export function LogoutLink({ className }: { className?: string }) {
  return (
    <Link
      aria-label="Log out and return to sign in"
      className={cx(
        "inline-flex min-h-10 items-center justify-center gap-2 rounded-full border border-white/58 bg-white/48 px-4 text-sm font-semibold text-ink/70 shadow-soft backdrop-blur transition hover:bg-white/75 hover:text-ink",
        className
      )}
      href="/login"
    >
      <LogOut aria-hidden="true" className="h-4 w-4" />
      Log out
    </Link>
  );
}