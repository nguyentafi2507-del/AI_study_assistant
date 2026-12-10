import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import "katex/dist/katex.min.css";
import "./globals.css";
import { Providers } from "@/components/Providers";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const viewport: Viewport = {
  themeColor: "#080818",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export const metadata: Metadata = {
  title: "Moon — Trợ lý học tập AI",
  description:
    "Moon: phân tích tài liệu, trò chuyện với AI Agent, tạo quiz, flashcard và lộ trình học cá nhân hoá",
  keywords: ["Moon", "AI", "study", "quiz", "flashcard", "PDF", "learning"],
  manifest: "/manifest.json",
  icons: { icon: "/icon.png", apple: "/brand/moon-logo.png" },
  appleWebApp: { capable: true, title: "Moon AI", statusBarStyle: "black-translucent" },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi" className={`${inter.variable} h-full`} suppressHydrationWarning>
      <body className="h-full antialiased" suppressHydrationWarning>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
