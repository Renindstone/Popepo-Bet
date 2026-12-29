import { AlertTag, RadarNumbers } from "@/components/semana/Radar";
import { alertLabel, pointsText, radarHeadline, reasonText } from "@/lib/frases";
import { tr } from "@/lib/i18n";
import type { Alert } from "@/lib/types";

function figuresText(a: Alert): string | null {
  if (!a.figures.length) return null;
  const parts = a.figures.map((f) => {
    const where =
      f.lineup === "confirmado"
        ? tr("en el once confirmado", "in the confirmed XI")
        : f.lineup === "probable"
          ? tr("en el once probable", "in the probable XI")
          : f.lineup === "sin_once"
            ? tr("once aún sin publicar", "XI not out yet")
            : tr("fuera del once", "not in the XI");
    return `${f.name}, ${where}`;
  });
  return tr(`Sus figuras: ${parts.join("; ")}.`, `Key players: ${parts.join("; ")}.`);
}

/** Aviso del radar de un equipo del partido: qué pasó, con cuánto lo daba la casa y si sus figuras juegan */
export function AlertBox({ alert }: { alert: Alert }) {
  const figures = figuresText(alert);
  const points = pointsText(alert.trend);
  const headline = radarHeadline(alert);
  return (
    <div
      className={`max-w-[72ch] border-t-[3px] px-3 py-2.5 text-interfaz ${
        alert.kind === "baja" ? "border-rojo bg-rojo-suave" : "border-tinta bg-tarjeta-suave"
      }`}
    >
      <h4 className="semi text-base leading-snug font-bold">{`${alert.name}: ${headline.charAt(0).toLowerCase()}${headline.slice(1)}`}</h4>
      {points && <p className="mt-0.5">{points}</p>}
      <p className="mt-0.5">{reasonText(alert.reason)}</p>
      {figures && <p className="mt-0.5">{figures}</p>}
      <p className="mt-1 text-nota text-grafito">{alert.caveat}</p>
      <RadarNumbers row={alert} />
    </div>
  );
}

/** Etiquetas de los avisos de una fila; al tocarlas se abre o se cierra el aviso entero */
export function AlertTags({ alerts, open, onToggle }: { alerts?: Alert[]; open: boolean; onToggle: () => void }) {
  if (!alerts?.length) return null;
  return (
    <button
      type="button"
      onClick={onToggle}
      aria-expanded={open}
      aria-label={tr(
        `${open ? "Ocultar" : "Ver"} el aviso: ${alerts.map(alertLabel).join(", ")}`,
        `${open ? "Hide" : "Show"} the alert: ${alerts.map(alertLabel).join(", ")}`,
      )}
      className="mt-1 flex min-h-6 flex-wrap items-center gap-1 text-left"
    >
      {alerts.map((a) => (
        <AlertTag key={a.team_id} alert={a} />
      ))}
    </button>
  );
}

export function AlertList({ alerts, className = "" }: { alerts?: Alert[]; className?: string }) {
  if (!alerts?.length) return null;
  return (
    <div className={`space-y-3 ${className}`}>
      {alerts.map((a) => (
        <AlertBox key={a.team_id} alert={a} />
      ))}
    </div>
  );
}
