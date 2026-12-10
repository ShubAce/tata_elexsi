import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { GeistMono } from "geist/font/mono";
import { THEME_SCRIPT, ThemeProvider } from "@/components/theme/theme";
import "./globals.css";

const inter = localFont({
  src: [
    { path: "./fonts/InterVariable.woff2", style: "normal", weight: "100 900" },
    { path: "./fonts/InterVariable-Italic.woff2", style: "italic", weight: "100 900" },
  ],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "LabelTwin — Labeling-as-Code", template: "%s · LabelTwin Studio" },
  description:
    "LabelTwin compiles medical-device labels from master data, rules and approved text, finds every label a regulatory change affects, rebuilds it after Regulatory Affairs approves, re-verifies it and logs each step in a tamper-evident ledger. Prototype on synthetic data.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#eceff4" },
    { media: "(prefers-color-scheme: dark)", color: "#050a14" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="dark" className={`${inter.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <head>
        {/* applies the stored theme before the first paint (no flash) */}
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  );
}
