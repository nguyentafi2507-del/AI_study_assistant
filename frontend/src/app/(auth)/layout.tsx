"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

type Mode = "dark" | "light";

const THEMES: Record<Mode, Record<string, string>> = {
  dark: {
    "--bg-primary": "#080818",
    "--bg-secondary": "#0d0d26",
    "--bg-tertiary": "#14143a",
    "--bg-elevated": "#1c1b4a",
    "--bg-hover": "#25235a",
    "--border-default": "rgba(150,130,255,0.16)",
    "--text-primary": "#eeeaff",
    "--text-secondary": "#a29ec9",
    "--text-muted": "#6663a3",
    "--accent-from": "#6d5efc",
    "--accent-to": "#a06bff",
  },
  light: {
    "--bg-primary": "#f5f0ff",
    "--bg-secondary": "#ffffff",
    "--bg-tertiary": "#f6f1ff",
    "--bg-elevated": "#e9ddff",
    "--bg-hover": "#ede4ff",
    "--border-default": "rgba(124,58,237,0.22)",
    "--text-primary": "#2e1065",
    "--text-secondary": "#6d4fa8",
    "--text-muted": "#9b87c4",
    "--accent-from": "#7c3aed",
    "--accent-to": "#c084fc",
  },
};

const BACKGROUNDS: Record<Mode, string> = {
  dark: "radial-gradient(800px 480px at 80% -5%, rgba(109,94,252,0.28), transparent 70%), radial-gradient(640px 460px at 0% 105%, rgba(160,107,255,0.18), transparent 70%), linear-gradient(135deg, #070716 0%, #0d0b2b 55%, #140f3a 100%)",
  light: "linear-gradient(135deg, #ede9fe 0%, #f5f3ff 50%, #fae8ff 100%)",
};

const STORAGE_KEY = "auth-mode";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  const [mode, setMode] = useState<Mode>("dark");

  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "light" || saved === "dark") setMode(saved);
    } catch {}
  }, []);

  const toggle = () => {
    const next: Mode = mode === "dark" ? "light" : "dark";
    setMode(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {}
  };

  return (
    <div
      className="min-h-dvh flex items-center justify-center px-4 sm:px-6 py-8 sm:py-12 transition-colors duration-300"
      style={{
        ...(THEMES[mode] as React.CSSProperties),
        background: BACKGROUNDS[mode],
        color: "var(--text-primary)",
      }}
    >
      <button
        type="button"
        onClick={toggle}
        aria-label={mode === "dark" ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
        title={mode === "dark" ? "Giao diện sáng" : "Giao diện tối"}
        className="fixed top-4 right-4 sm:top-5 sm:right-5 z-50 w-11 h-11 sm:w-12 sm:h-12 rounded-full flex items-center justify-center transition-all hover:brightness-110"
        style={{
          background: "var(--bg-secondary)",
          border: "1px solid var(--border-default)",
          color: "var(--accent-from)",
          boxShadow: "0 6px 20px rgba(0,0,0,0.2)",
        }}
      >
        {mode === "dark" ? <Sun size={22} /> : <Moon size={22} />}
      </button>

      <div className="w-full max-w-[486px]">{children}</div>
    </div>
  );
}