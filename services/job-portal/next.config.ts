import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Standalone output → a minimal self-contained server bundle for the Docker
  // image (no node_modules copy needed at runtime).
  output: "standalone",
  // Fonts are self-hosted by next/font at build time; no external requests at
  // runtime. Keep images unoptimized so the container needs no image service.
  images: { unoptimized: true },
};

export default nextConfig;
