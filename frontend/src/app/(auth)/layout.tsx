import React from "react";

const DARK_THEME: Record<string, string> = {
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
};

const DARK_BACKGROUND =
  "radial-gradient(800px 480px at 80% -5%, rgba(109,94,252,0.28), transparent 70%), radial-gradient(640px 460px at 0% 105%, rgba(160,107,255,0.18), transparent 70%), linear-gradient(135deg, #070716 0%, #0d0b2b 55%, #140f3a 100%)";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="min-h-dvh flex items-center justify-center px-4 sm:px-6 py-8 sm:py-12"
      style={{
        ...(DARK_THEME as React.CSSProperties),
        background: DARK_BACKGROUND,
        color: "var(--text-primary)",
      }}
    >
      <div className="w-full max-w-[486px]">{children}</div>
    </div>
  );
}
