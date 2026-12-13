import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV !== "production";

/**
 * S5 — Content-Security-Policy.
 * CSP_MODE: "enforce" (mặc định khi build production) | "report-only" (mặc định ở dev) | "off" (quay lui nhanh).
 *
 * Giới hạn đã biết: Next.js App Router chèn script inline cho hydration; nonce/hash cần middleware + render động
 * (mất static/PWA cache nên không phù hợp Free-tier) → `script-src` giữ 'unsafe-inline' (không 'unsafe-eval' ở production).
 * `object-src 'self' blob:` (không phải 'none') vì trình xem PDF của Chrome kế thừa CSP của trang khi mở blob: PDF trong iframe.
 */
const cspMode = (process.env.CSP_MODE || (isDev ? "report-only" : "enforce")).toLowerCase();

function apiOrigin(): string {
  try {
    return new URL(process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1").origin;
  } catch {
    return "http://localhost:8000";
  }
}

function buildCsp(): string {
  const api = apiOrigin();
  const directives = [
    "default-src 'self'",
    `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:" + ` ${api}`,
    "font-src 'self' data:",
    `connect-src 'self' ${api}${isDev ? " ws: http://localhost:* http://127.0.0.1:*" : ""}`,
    "media-src 'self' blob: data:",
    "frame-src 'self' blob:",
    "worker-src 'self' blob:",
    "manifest-src 'self'",
    "object-src 'self' blob:",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ];
  return directives.join("; ");
}

const securityHeaders: { key: string; value: string }[] = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(self), geolocation=()" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
];

if (cspMode !== "off") {
  securityHeaders.push({
    key: cspMode === "enforce" ? "Content-Security-Policy" : "Content-Security-Policy-Report-Only",
    value: buildCsp(),
  });
}

const nextConfig: NextConfig = {
  // Bật standalone output khi triển khai Docker/Render web service
  ...(process.env.NEXT_OUTPUT_STANDALONE === "true" ? { output: "standalone" as const } : {}),

  async headers() {
    return [
      {
        source: "/(.*)",
        headers: securityHeaders,
      },
    ];
  },

  images: {
    remotePatterns: [
      {
        protocol: "http",
        hostname: "localhost",
      },
      {
        protocol: "http",
        hostname: "backend",
      },
    ],
  },
};

export default nextConfig;
