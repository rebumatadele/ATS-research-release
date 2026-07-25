"use client";

import { useT } from "@/lib/i18n";
import { WovenBand } from "./ui";

export function Footer() {
  const { t, lang } = useT();
  return (
    <footer className="mt-16">
      <div className="mx-auto max-w-6xl px-5">
        <WovenBand thin className="rounded-full" />
      </div>
      <div className="mx-auto flex max-w-6xl flex-col items-center gap-1 px-5 py-8 text-center">
        <span lang={lang} className={`text-sm font-semibold ${lang === "am" ? "am" : ""}`} style={{ color: "var(--ink)" }}>
          {t("app.name")}
        </span>
        <span className="text-xs" style={{ color: "var(--faint)" }}>{t("footer.built")}</span>
      </div>
    </footer>
  );
}
