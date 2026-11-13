import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Bật standalone output để Docker chỉ cần copy file tối thiểu
//   output: "standalone",

  // Allow cross-origin images if needed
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
