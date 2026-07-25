"use client";

// Small MESOB UI kit shared across pages.

import Link from "next/link";
import type { ReactNode } from "react";

export function WovenBand({ thin = false, className = "" }: { thin?: boolean; className?: string }) {
  return <div aria-hidden className={`woven-band ${thin ? "woven-band-thin" : ""} ${className}`} />;
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`card ${className}`}>{children}</div>;
}

type Tone = "neutral" | "primary" | "good" | "warn" | "danger" | "green" | "gold" | "purple";
const toneVar: Record<Tone, string> = {
  neutral: "var(--muted)", primary: "var(--primary)", good: "var(--good)",
  warn: "var(--warn)", danger: "var(--danger)", green: "var(--band-green)",
  gold: "var(--band-gold)", purple: "var(--band-purple)",
};

export function Badge({ children, tone = "neutral", lang }: { children: ReactNode; tone?: Tone; lang?: string }) {
  const c = toneVar[tone];
  return (
    <span
      lang={lang}
      className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold"
      style={{ color: c, background: `color-mix(in srgb, ${c} 13%, transparent)` }}
    >
      {children}
    </span>
  );
}

export function Chip({ children, lang, active = false }: { children: ReactNode; lang?: string; active?: boolean }) {
  return (
    <span
      lang={lang}
      className="inline-flex items-center rounded-full border px-3 py-1 text-sm"
      style={{
        borderColor: active ? "var(--primary)" : "var(--hairline)",
        background: active ? "var(--primary-soft)" : "var(--surface-2)",
        color: active ? "var(--primary-ink)" : "var(--ink)",
      }}
    >
      {children}
    </span>
  );
}

export function Button({
  children, href, onClick, variant = "primary", type = "button", disabled = false, className = "",
}: {
  children: ReactNode; href?: string; onClick?: () => void;
  variant?: "primary" | "ghost" | "outline"; type?: "button" | "submit"; disabled?: boolean; className?: string;
}) {
  const base = "inline-flex items-center justify-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold transition-colors disabled:opacity-50";
  const styles: Record<string, string> = {
    primary: "text-white",
    ghost: "",
    outline: "border",
  };
  const inline =
    variant === "primary"
      ? { background: "var(--primary)", color: "#fff" }
      : variant === "outline"
      ? { borderColor: "var(--hairline)", background: "var(--surface)", color: "var(--ink)" }
      : { background: "transparent", color: "var(--primary-ink)" };
  const cls = `${base} ${styles[variant]} ${className}`;
  if (href) return <Link href={href} className={cls} style={inline}>{children}</Link>;
  return <button type={type} onClick={onClick} disabled={disabled} className={cls} style={inline}>{children}</button>;
}

// Horizontal meter (0..1) in a woven-gold fill.
export function Meter({ value, tone = "primary" }: { value: number; tone?: Tone }) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  return (
    <div className="h-2 w-full overflow-hidden rounded-full" style={{ background: "var(--surface-2)" }}>
      <div className="h-full rounded-full" style={{ width: `${pct}%`, background: toneVar[tone] }} />
    </div>
  );
}

export function ScoreRing({ score }: { score: number }) {
  const tone = score >= 70 ? "var(--good)" : score >= 50 ? "var(--band-gold)" : "var(--warn)";
  return (
    <div
      className="relative grid place-items-center rounded-full"
      style={{
        width: 88, height: 88,
        background: `conic-gradient(${tone} ${score * 3.6}deg, var(--surface-2) 0deg)`,
      }}
    >
      <div className="grid place-items-center rounded-full" style={{ width: 68, height: 68, background: "var(--surface)" }}>
        <span className="text-2xl font-bold" style={{ color: tone }}>{score}</span>
      </div>
    </div>
  );
}
