import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The Docker image needs a small self-contained server; `npm start` needs the normal build.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
};

export default nextConfig;
