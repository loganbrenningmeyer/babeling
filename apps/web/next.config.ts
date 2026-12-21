import { PROXY_BODY_LIMIT } from "./lib/uploadLimits";
import { codeInspectorPlugin } from "code-inspector-plugin";
import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

const nextConfig: NextConfig = {
  async redirects() {
    return [{ source: "/review", destination: "/vocabulary", permanent: true }];
  },
  turbopack: {
    rules: codeInspectorPlugin({ bundler: "turbopack", editor: "code" }),
  },
  experimental: {
    proxyClientMaxBodySize: PROXY_BODY_LIMIT,
    turbopackFileSystemCacheForDev: false,
  },
};

export default function config(phase: string): NextConfig {
  const apiUrl = process.env.NEXT_PUBLIC_API_URL;
  if (phase === PHASE_DEVELOPMENT_SERVER && apiUrl) {
    // Uvicorn listens on IPv4 locally. An unrelated service may own IPv6 localhost.
    process.env.NEXT_PUBLIC_API_URL = apiUrl.replace(
      /^http:\/\/localhost(?=[:/]|$)/i,
      "http://127.0.0.1",
    );
  }

  if (phase === PHASE_DEVELOPMENT_SERVER && process.env.BABELING_LOCAL_PROD_AUTH === "1") {
    return {
      ...nextConfig,
      distDir: ".next/prod-auth",
      allowedDevOrigins: ["local.babeling.app"],
      env: { NEXT_PUBLIC_ARABIC_BETA: "1" },
    };
  }
  return nextConfig;
}
