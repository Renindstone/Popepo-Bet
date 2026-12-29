import { ESCRITORIO, useApi } from "./api";

export { ESCRITORIO };

export type FuenteConClave = "bsd" | "oddspapi";

/** Estado de la app (GET /escritorio/estado). Las claves nunca vuelven: solo si están puestas */
export interface EstadoEscritorio {
  listo: boolean;
  internet: boolean;
  claves: Record<FuenteConClave, boolean>;
}

/** Se mira cada pocos segundos hasta que hay modelo, y después ya no */
export function useEscritorio() {
  return useApi<EstadoEscritorio>(ESCRITORIO ? "/escritorio/estado" : null, {
    refreshInterval: (d) => (d?.listo ? 0 : 2_000),
  });
}
