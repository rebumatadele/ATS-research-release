"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useT } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";
import { WovenBand } from "./ui";

export function Header() {
  const { t, lang, setLang } = useT();
  const { theme, toggle } = useTheme();
  const pathname = usePathname();

  const nav = [
    { href: "/", label: t("nav.jobs") },
    { href: "/recruiter", label: t("nav.recruiter") },
    { href: "/admin", label: "Admin" },
  ];

  return (
    <header className="sticky top-0 z-20" style={{ background: "color-mix(in srgb, var(--ground) 90%, transparent)", backdropFilter: "blur(8px)" }}>
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3">
        <Link href="/" className="flex items-center gap-2.5">
          <span aria-hidden className="grid h-9 w-9 place-items-center rounded-lg text-lg font-bold"
            style={{ background: "var(--primary)", color: "#fff" }}>
            T
          </span>
          <span className="flex flex-col leading-none">
            <span className="text-lg font-bold" style={{ color: "var(--ink)" }}>{t("app.name")}</span>
            <span className="text-[11px]" style={{ color: "var(--faint)" }}>{t("app.tagline")}</span>
          </span>
        </Link>

        <nav className="flex items-center gap-1">
          {nav.map((n) => {
            const active = n.href === "/" ? pathname === "/" : pathname.startsWith(n.href);
            return (
              <Link key={n.href} href={n.href}
                className="rounded-full px-3.5 py-1.5 text-sm font-semibold transition-colors"
                style={{ color: active ? "var(--primary-ink)" : "var(--muted)", background: active ? "var(--primary-soft)" : "transparent" }}>
                {n.label}
              </Link>
            );
          })}
          <button onClick={() => setLang(lang === "en" ? "am" : "en")}
            className="ml-1 rounded-full border px-3 py-1.5 text-sm font-semibold"
            style={{ borderColor: "var(--hairline)", color: "var(--ink)" }}
            aria-label="Switch language">
            <span className={lang === "en" ? "am" : ""}>{t("lang.toggle")}</span>
          </button>
          <button onClick={toggle}
            className="grid h-9 w-9 place-items-center rounded-full border"
            style={{ borderColor: "var(--hairline)", color: "var(--ink)" }}
            aria-label={t("theme.toggle")} title={t("theme.toggle")}>
            {theme === "light" ? "🌙" : "☀️"}
          </button>
        </nav>
      </div>
      <div className="mx-auto max-w-6xl px-5 pb-2">
        <WovenBand className="rounded-full" />
      </div>
    </header>
  );
}
