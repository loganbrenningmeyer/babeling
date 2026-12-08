import { codeInspectorPlugin } from "code-inspector-plugin";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async redirects() {
    return [{ source: "/review", destination: "/vocabulary", permanent: true }];
  },
  turbopack: {
    rules: codeInspectorPlugin({ bundler: "turbopack", editor: "code" }),
  },
  experimental: {
    turbopackFileSystemCacheForDev: false,
  },
};

export default nextConfig;
