import type { Metadata, Viewport } from "next";
import { Inter, Noto_Sans_Ethiopic } from "next/font/google";
import "./globals.css";
import { LangProvider } from "@/lib/i18n";
import { ThemeProvider } from "@/lib/theme";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";

// Self-hosted at build time by next/font (no runtime CDN request).
const inter = Inter({ subsets: ["latin"], variable: "--font-latin", display: "swap" });
const ethiopic = Noto_Sans_Ethiopic({
  subsets: ["ethiopic"], weight: ["400", "600", "700"],
  variable: "--font-ethiopic", display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "Talent Portal — Fair bilingual hiring",
    template: "%s · Talent Portal",
  },
  description:
    "A fair, bilingual (Amharic–English) applicant tracking portal for Ethiopian recruitment — accurate résumé parsing, transparent candidate matching, and built-in fairness across language groups.",
  applicationName: "Talent Portal",
  authors: [{ name: "Rebuma Tadele Debebe" }],
  keywords: [
    "applicant tracking system", "Ethiopia", "Amharic", "bilingual hiring",
    "fair AI recruitment", "résumé matching", "talent portal",
  ],
  openGraph: {
    title: "Talent Portal — Fair bilingual hiring",
    description:
      "Fair, bilingual (Amharic–English) applicant tracking with transparent, explainable candidate matching.",
    siteName: "Talent Portal",
    locale: "en_US",
    type: "website",
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F7F1E3" },
    { media: "(prefers-color-scheme: dark)", color: "#17110B" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${inter.variable} ${ethiopic.variable}`} suppressHydrationWarning>
      <body className="min-h-screen flex flex-col">
        <ThemeProvider>
          <LangProvider>
            <Header />
            <main className="flex-1 w-full">{children}</main>
            <Footer />
          </LangProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
