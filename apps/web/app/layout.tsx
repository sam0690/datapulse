import type { Metadata, Viewport } from "next";
import { Chivo, Chivo_Mono } from "next/font/google";

import { Providers } from "@/components/providers";

import "./globals.css";

const chivo = Chivo({ subsets: ["latin"], variable: "--font-chivo", display: "swap" });
const chivoMono = Chivo_Mono({ subsets: ["latin"], variable: "--font-chivo-mono", display: "swap" });

export const metadata: Metadata = {
  title: "DataPulse: pipeline incidents, tasks and handovers",
  description: "The data monitoring team's workspace for pipeline incidents, tasks, shift handover and pipeline docs.",
  icons: { icon: "/favicon.svg" },
};
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#ffffff" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${chivo.variable} ${chivoMono.variable}`}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
