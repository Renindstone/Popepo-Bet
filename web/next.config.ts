import type { NextConfig } from "next";

// La app de escritorio lleva el panel como archivos fijos que sirve la API (docs/adr/0012): sin Node en la PC del usuario
const escritorio = process.env.POPEPO_ESCRITORIO === "1";

const nextConfig: NextConfig = {
  ...(escritorio && {
    output: "export" as const,
    env: { NEXT_PUBLIC_ESCRITORIO: "1", NEXT_PUBLIC_API_URL: "" }, // la API está en el mismo origen
  }),
  // La exportación fija no los admite («PPR cannot be enabled in export mode»)
  cacheComponents: !escritorio,
  partialPrefetching: !escritorio,
  // «Semana» pasó a llamarse «Sorpresas» (29-10-2026); los enlaces viejos conservan su ?semana=
  ...(!escritorio && {
    async redirects() {
      return [{ source: "/semana", destination: "/sorpresas", permanent: false }];
    },
  }),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
