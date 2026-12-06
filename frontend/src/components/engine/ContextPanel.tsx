import { useAppStore } from '@/store/appStore';
import { ENGINE_NAME, PROFILES, formatSelection } from '@/types/engine';
import type { Conversation } from '@/types/conversation';
import type { AnswerMeta, ChatMessage } from '@/types/chat';

const EVIDENCE_BADGES: Record<NonNullable<AnswerMeta['evidence_status']>, { label: string; color: string }> = {
  high: { label: 'Evidencia alta', color: 'insignia-exito' },
  medium: { label: 'Evidencia media', color: 'insignia-aviso' },
  insufficient: { label: 'Evidencia insuficiente', color: 'insignia-peligro' },
};

const RISK_BADGES: Record<NonNullable<AnswerMeta['risk_assessment']>['level'], { label: string; color: string }> = {
  low: { label: 'Riesgo bajo', color: 'insignia-exito' },
  medium: { label: 'Riesgo medio', color: 'insignia-aviso' },
  high: { label: 'Riesgo alto', color: 'insignia-peligro' },
};

/** Respuesta más reciente del asistente con metadatos (recorre desde el final, sin copiar el array). */
function lastAnswer(conversation: Conversation | null): (ChatMessage & { response: AnswerMeta }) | undefined {
  const messages = conversation?.messages ?? [];
  for (let i = messages.length - 1; i >= 0; i--) {
    const message = messages[i];
    if (message.response && !message.response.needs_clarification) {
      return message as ChatMessage & { response: AnswerMeta };
    }
  }
  return undefined;
}

interface ContextPanelProps {
  conversation: Conversation | null;
}

/**
 * Dos bloques separados a propósito, porque la versión se puede cambiar a mitad del chat:
 * - "Próxima pregunta": la selección actual (lo que se usará al enviar).
 * - "Última respuesta": para qué versión se respondió y con qué evidencia.
 */
export function ContextPanel({ conversation }: ContextPanelProps) {
  const sel = useAppStore().engineSelection;

  const answer = lastAnswer(conversation);
  const response = answer?.response;
  const evidence = response?.evidence_status && EVIDENCE_BADGES[response.evidence_status];
  const risk = response?.risk_assessment && RISK_BADGES[response.risk_assessment.level];
  const hasSources = (response?.sources?.length ?? 0) > 0;
  const answeredFor = formatSelection(answer?.engine_version, answer?.profile);
  const selectionChanged =
    !!answer?.engine_version &&
    (answer.engine_version !== sel.engine_version || answer.profile !== sel.profile);

  const items = [
    { label: 'Motor', value: ENGINE_NAME },
    { label: 'Versión', value: sel.engine_version || 'Sin seleccionar' },
    { label: 'Tipo de usuario', value: PROFILES.find((p) => p.value === sel.profile)?.label ?? 'Sin seleccionar' },
  ];

  return (
    <div className="w-64 flex-shrink-0 border-l border-contraste/5 bg-panel/50 p-4 hidden xl:flex flex-col gap-4 overflow-y-auto">
      <h3 className="titulo-seccion">Próxima pregunta</h3>

      <dl className="space-y-3">
        {items.map(({ label, value }) => (
          <div key={label} className="min-w-0">
            <dt className="text-[11px] text-texto-500">{label}</dt>
            <dd className="truncate text-xs text-texto-200">{value}</dd>
          </div>
        ))}
      </dl>

      <div className="space-y-2 border-t border-contraste/5 pt-4">
        <h3 className="titulo-seccion">Última respuesta</h3>
        {response ? (
          <>
            {answeredFor && (
              <div className="text-xs text-texto-200">
                Para <span className="font-medium text-marca-400">{answeredFor}</span>
              </div>
            )}
            {evidence && <div className={`${evidence.color} w-full px-3 py-2`}>{evidence.label}</div>}
            {risk && <div className={`${risk.color} w-full px-3 py-2`}>{risk.label}</div>}
            {response.documents_consulted !== undefined && (
              <div className="text-xs text-texto-400">Documentos consultados: {response.documents_consulted}</div>
            )}
            {hasSources && <div className="text-xs text-texto-400">Respuesta con fuentes documentales</div>}
            {selectionChanged && (
              <p className="text-[11px] leading-snug text-aviso-400">
                Has cambiado la selección: la próxima pregunta se responderá para{' '}
                {formatSelection(sel.engine_version, sel.profile) || 'la nueva selección'}.
              </p>
            )}
          </>
        ) : (
          <div className="insignia-neutra w-full px-3 py-2 font-normal">Sin consulta aún</div>
        )}
      </div>
    </div>
  );
}
