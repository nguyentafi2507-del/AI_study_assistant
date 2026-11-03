"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

type Mode = "dark" | "light";

const THEMES: Record<Mode, Record<string, string>> = {
  dark: {
    "--bg-primary": "#0f0f13",
    "--bg-secondary": "#16161d",
    "--bg-tertiary": "#1e1e2a",
    "--bg-elevated": "#232330",
    "--bg-hover": "#2a2a3a",
    "--border-default": "rgba(255,255,255,0.10)",
    "--text-primary": "#f0f0f5",
    "--text-secondary": "#9999b3",
    "--text-muted": "#5a5a7a",
    "--accent-from": "#6366f1",
    "--accent-to": "#8b5cf6",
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
  dark: "linear-gradient(135deg, #0f0f13 0%, #181428 50%, #1e1434 100%)",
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
      className="min-h-screen flex items-center justify-center px-6 py-12 transition-colors duration-300"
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
        className="fixed top-5 right-5 z-50 w-12 h-12 rounded-full flex items-center justify-center transition-all hover:brightness-110"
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