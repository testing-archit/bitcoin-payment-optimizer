import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/app-shell";

const space = Space_Grotesk({ subsets: ["latin"], variable: "--font-space", weight: ["400", "500", "600", "700"] });
const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono-jb" });

export const metadata: Metadata = {
  title: "PayGraph · Bitcoin Payment Optimizer",
  description: "Research simulator comparing traditional Bitcoin wallet payments against multi-objective on-chain and Lightning optimization.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${space.variable} ${inter.variable} ${mono.variable}`}>
      <body>
        <div className="backdrop" aria-hidden="true"><div className="grid" /><div className="blob b1" /><div className="blob b2" /><div className="blob b3" /></div>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
