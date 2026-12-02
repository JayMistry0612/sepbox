import type { Metadata } from "next";
import { Geist, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const geist = Geist({
  subsets: ["latin"],
  variable: "--font-geist",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
});

export const metadata: Metadata = {
  title: "SEPBox Inspector — Stellar Anchor Workbench",
  description:
    "Live Traffic Stream, Chaos Fault Injector, and Webhook Replay Console for SEPBox Anchor Engine",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`dark ${geist.variable} ${jetbrainsMono.variable}`}
    >
      <body className="bg-canvas text-text-primary font-sans antialiased selection:bg-accent/25 selection:text-text-primary">
        {children}
      </body>
    </html>
  );
}
