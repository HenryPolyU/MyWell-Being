import Link from "next/link";
import type { ReactNode } from "react";
import { cx } from "@/lib/utils";

type ButtonProps = {
  children: ReactNode;
  href?: string;
  onClick?: () => void;
  type?: "button" | "submit";
  variant?: "primary" | "secondary" | "ghost";
  className?: string;
  disabled?: boolean;
};

export function Button({
  children,
  href,
  onClick,
  type = "button",
  variant = "primary",
  className,
  disabled = false
}: ButtonProps) {
  const classes = cx(
    "inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-5 py-2.5 text-sm font-semibold transition duration-200 focus:outline-none focus:ring-2 focus:ring-reef/35",
    variant === "primary" && "bg-reef text-white shadow-glow hover:-translate-y-0.5 hover:bg-[#217f89]",
    variant === "secondary" &&
      "border border-white/60 bg-white/70 text-ink shadow-soft backdrop-blur hover:-translate-y-0.5 hover:bg-white",
    variant === "ghost" && "text-ink/75 hover:bg-white/40 hover:text-ink",
    disabled && "pointer-events-none opacity-45",
    className
  );

  if (href) {
    return (
      <Link className={classes} href={href}>
        {children}
      </Link>
    );
  }

  return (
    <button className={classes} disabled={disabled} onClick={onClick} type={type}>
      {children}
    </button>
  );
}
