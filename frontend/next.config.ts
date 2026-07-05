import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Single-origin static export: FastAPI serves this build's output and
  // every /api/* route from the same port in production (planning/PLAN.md
  // section 11). Rewrites are not supported alongside output: 'export', so
  // lib/api.ts targets http://localhost:8000 directly in dev instead.
  output: "export",
};

export default nextConfig;
