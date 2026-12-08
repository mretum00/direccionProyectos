import { useState } from 'react';
import { AlertTriangle, ChevronDown, ShieldAlert, ShieldCheck, ShieldX, type LucideIcon } from 'lucide-react';
import type {
  AnswerMeta,
  ClaimCheckStatus,
  ClaimVerification,
  EvidenceSufficiency,
  RequestedEvidenceStatus,
  RiskAssessment,
  RiskLevel as RiskLevelValue,
  SafetyAlert,
  Source,
} from '@/types/chat';
import { Callout, StatusChip, type Tone } from '@/components/ui/Callout';
import { TONES } from '@/components/ui/tones';

// --- Nivel de riesgo ---------------------------------------------------------------------

const RISK_LEVELS: Record<RiskLevelValue, { label: string; tone: Tone; icon: LucideIcon }> = {
  low: { label: 'Riesgo bajo', tone: 'success', icon: ShieldCheck },
  medium: { label: 'Riesgo medio', tone: 'warning', icon: ShieldAlert },
  high: { label: 'Riesgo alto', tone: 'danger', icon: ShieldX },
};

/**
 * Nivel de riesgo de la consulta (reglas fijas del backend, sin el LLM). Se ve de entrada como
 * una etiqueta; los motivos se despliegan al pulsarla.
 */
export function RiskLevel({ risk }: { risk?: RiskAssessment }) {
  const [open, setOpen] = useState(false);
  if (!risk) return null;
  const { label, tone, icon: Icon } = RISK_LEVELS[risk.level];

  return (
    <div className="space-y-1.5">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label={`${label}: ${open ? 'ocultar motivos' : 'ver por qué'}`}
        title={open ? 'Ocultar motivos' : 'Ver por qué'}
        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-opacity hover:opacity-80 ${TONES[tone].chip}`}
      >
        <Icon className="h-3.5 w-3.5" />
        {label}
        <ChevronDown className={`h-3 w-3 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="space-y-1.5 pl-1 text-xs leading-relaxed text-texto-400 animate-in">
          <ul className="list-disc space-y-1 pl-4 marker:text-texto-600">
            {risk.reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
          <p className="text-[11px] text-texto-500">
            Calculado con reglas fijas a partir de la pregunta y de la documentación, sin la IA.
          </p>
        </div>
      )}
    </div>
  );
}

// --- Avisos de seguridad -------------------------------------------------------------------

/** Avisos deterministas del backend: siempre los primeros de la respuesta. */
export function SafetyAlerts({ alerts }: { alerts: SafetyAlert[] }) {
  if (alerts.length === 0) return null;
  return (
    <div className="space-y-2" aria-label="Avisos de seguridad">
      {alerts.map((alert) => {
        const critical = alert.severity === 'critical';
        return (
          <Callout
            key={alert.code}
            tone={critical ? 'danger' : 'warning'}
            icon={AlertTriangle}
            title={alert.title}
            role={critical ? 'alert' : 'note'}
          >
            <p className="text-sm leading-relaxed text-texto-200">{alert.message}</p>
          </Callout>
        );
      })}
    </div>
  );
}

// --- Comprobaciones automáticas -------------------------------------------------------------

interface CheckItem {
  text: string;
  label: string;
  tone: Tone;
  excerpt?: string | null;
  meta?: string;
}

interface CheckRowProps {
  tone: Tone;
  title: string;
  chip: string;
  summary: string;
  items: CheckItem[];
  note: string;
}

/**
 * Una comprobación (cobertura documental o revisión de afirmaciones): resultado y resumen de
 * una línea; el detalle de cada dato se despliega bajo demanda para no alargar la respuesta.
 */
function CheckRow({ tone, title, chip, summary, items, note }: CheckRowProps) {
  const [open, setOpen] = useState(false);

  return (
    <div className="space-y-1.5 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="text-xs font-medium text-texto-200">{title}</h4>
        <StatusChip tone={tone}>{chip}</StatusChip>
      </div>
      <p className="text-xs leading-relaxed text-texto-400">{summary}</p>
      {items.length > 0 && (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="flex items-center gap-1 text-xs font-medium text-marca-400 transition-colors hover:text-marca-300"
        >
          <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? 'rotate-180' : ''}`} />
          {open ? 'Ocultar detalle' : `Ver detalle (${items.length})`}
        </button>
      )}
      {open && (
        <div className="space-y-2 pt-1 animate-in">
          {items.map((item, index) => (
            <div key={`${index}-${item.text}`} className="space-y-1.5 rounded-md bg-fondo/50 px-3 py-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-texto-200">{item.text}</span>
                <StatusChip tone={item.tone}>{item.label}</StatusChip>
              </div>
              {item.excerpt && (
                <blockquote className="border-l-2 border-contraste/20 pl-3 text-xs italic text-texto-400">
                  “{item.excerpt}”
                </blockquote>
              )}
              {item.meta && <p className="text-[11px] text-texto-500">{item.meta}</p>}
            </div>
          ))}
          <p className="text-[11px] leading-relaxed text-texto-500">{note}</p>
        </div>
      )}
    </div>
  );
}

// Mismo estado, misma etiqueta y mismo color en las dos comprobaciones.
const ITEM_STATUS: Record<RequestedEvidenceStatus | ClaimCheckStatus, { label: string; tone: Tone }> = {
  supported: { label: 'Respaldado', tone: 'success' },
  not_found: { label: 'No localizado', tone: 'warning' },
  uncertain: { label: 'No concluyente', tone: 'warning' },
  unverified: { label: 'No verificado', tone: 'warning' },
  conflicting: { label: 'Contradictorio', tone: 'danger' },
};

/** Cobertura documental (R07): ¿tienen cita los datos que pide la pregunta? */
function sufficiencyCheck(sufficiency?: EvidenceSufficiency): CheckRowProps | null {
  if (!sufficiency || sufficiency.status === 'not_run') return null;

  const items = sufficiency.requested_items;
  const supported = items.filter((item) => item.status === 'supported').length;
  const results: Record<Exclude<EvidenceSufficiency['status'], 'not_run'>, { tone: Tone; chip: string }> = {
    sufficient: { tone: 'success', chip: 'Completa' },
    partial: { tone: 'warning', chip: 'Parcial' },
    insufficient: { tone: 'warning', chip: 'Sin datos' },
    unavailable: { tone: 'warning', chip: 'No disponible' },
  };

  return {
    ...results[sufficiency.status],
    title: 'Cobertura documental',
    summary:
      sufficiency.status === 'unavailable'
        ? 'No se pudo comprobar si los fragmentos contienen los datos solicitados. Por precaución, no se ha generado una respuesta técnica.'
        : `${supported} de ${items.length} datos solicitados tienen una cita localizada en los fragmentos recuperados.`,
    items: items.map((item) => ({ text: item.item, ...ITEM_STATUS[item.status], excerpt: item.evidence_excerpt })),
    note: 'Comprobación automática y orientativa: una cita literal no demuestra por sí sola que la interpretación sea correcta.',
  };
}

/** Revisión de afirmaciones: ¿cada afirmación tiene un extracto que la respalde? */
function claimsCheck(verification?: ClaimVerification, sources?: Source[]): CheckRowProps | null {
  if (!verification || verification.status === 'not_run' || verification.status === 'no_claims') return null;

  const unavailable = verification.status === 'unavailable';
  const restricted = verification.answer_restricted === true;
  const blocked = restricted && verification.claims_supported === 0;
  const reviewed = verification.status === 'reviewed';

  const chip = reviewed
    ? 'Respaldada'
    : unavailable
      ? 'No disponible'
      : blocked
        ? 'Respuesta bloqueada'
        : restricted
          ? 'Respuesta limitada'
          : 'Requiere revisión';
  const summary = unavailable
    ? 'No se pudo completar la revisión automática.'
    : blocked
      ? 'No se muestra la respuesta generada porque ninguna afirmación obtuvo una cita literal validada.'
      : restricted
        ? 'La respuesta se ha limitado a las afirmaciones con una cita literal validada.'
        : `${verification.claims_supported} de ${verification.claims_total} afirmaciones tienen un extracto localizado compatible.`;

  const documentsOf = (ids: string[] = []): string | undefined => {
    const names = ids
      .map((id) => sources?.find((source) => source.id === id)?.document)
      .filter((name): name is string => Boolean(name));
    return names.length > 0 ? `Fuentes: ${Array.from(new Set(names)).join(', ')}` : undefined;
  };

  return {
    tone: reviewed ? 'success' : 'warning',
    title: 'Revisión de afirmaciones',
    chip,
    summary,
    items: verification.claims.map((claim) => ({
      text: claim.claim,
      ...ITEM_STATUS[claim.status],
      excerpt: claim.evidence_excerpt,
      meta: documentsOf(claim.source_ids),
    })),
    note: 'Revisión automática y orientativa; puede no detectar todas las afirmaciones. En procedimientos críticos, contrasta la documentación original.',
  };
}

/** Las comprobaciones automáticas de una respuesta, juntas en un único bloque neutro. */
export function AutomaticChecks({ response, sources }: { response?: AnswerMeta; sources?: Source[] }) {
  const checks = [sufficiencyCheck(response?.evidence_sufficiency), claimsCheck(response?.claim_verification, sources)]
    .filter((check): check is CheckRowProps => check !== null);
  if (checks.length === 0) return null;

  return (
    <section aria-label="Comprobaciones automáticas" className="rounded-lg border border-contraste/10">
      <h3 className="titulo-seccion px-4 pt-3">Comprobaciones automáticas</h3>
      <div className="divide-y divide-contraste/5">
        {checks.map((check) => (
          <CheckRow key={check.title} {...check} />
        ))}
      </div>
    </section>
  );
}
