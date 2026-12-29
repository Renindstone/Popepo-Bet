import type { Metadata } from "next";
import { Suspense } from "react";
import { PartidoView } from "@/components/partido/PartidoView";
import { Loading } from "@/components/ui";

export const metadata: Metadata = { title: "Partido" };

// En la app de escritorio la página es un archivo fijo: se genera una sola y la API la sirve para cualquier partido
export function generateStaticParams() {
  return [{ id: "0" }];
}

export default function Page() {
  return (
    <Suspense fallback={<Loading lines={6} />}>
      <PartidoView />
    </Suspense>
  );
}
