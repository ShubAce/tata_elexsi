import type { NextConfig } from "next";

/** LabelTwin Studio talks to the LabelTwin API (FastAPI, port 8765) through same-origin rewrites. */
const API = process.env.LABELTWIN_API ?? "http://127.0.0.1:8765";

const nextConfig: NextConfig = {
  // NEXT_DIST_DIR=.next-prod keeps a production build (start_studio.ps1 -Prod) apart from the dev server's .next
  distDir: process.env.NEXT_DIST_DIR || ".next",
  reactStrictMode: true,
  devIndicators: false,
  images: { unoptimized: true },
  experimental: {
    proxyTimeout: 180_000,
    // client router cache: revisiting a page within a minute is instant (no server round trip)
    staleTimes: { dynamic: 60, static: 300 },
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${API}/api/:path*` },
      { source: "/files/:path*", destination: `${API}/files/:path*` },
    ];
  },
};

export default nextConfig;
