import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  reactCompiler: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // O navegador fala só com o Next, que repassa /api/* para o FastAPI: assim não é preciso liberar CORS no backend
  async rewrites() {
    return [{ source: "/api/:caminho*", destination: "http://127.0.0.1:8000/:caminho*" }];
  },
};

export default nextConfig;
