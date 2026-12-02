import { useState } from 'react';
import { ChevronDown } from 'lucide-react';
import type { Source } from '@/types/chat';
import { SourceCard } from './SourceCard';
import { SourceModal } from './SourceModal';

/** Número de referencias principales visibles antes de desplegar el resto. */
const VISIBLE_SOURCES = 3;

interface EvidencePanelProps {
  sources: Source[];
}

// Separa las referencias relacionadas con la respuesta de los fragmentos que
// solo se recuperaron como contexto. Estos últimos siguen disponibles para
// mantener la transparencia, pero no se mezclan con la evidencia de la respuesta.
export function EvidencePanel({ sources }: EvidencePanelProps) {
  const [selected, setSelected] = useState<Source | null>(null);
  const [expandedReferences, setExpandedReferences] = useState(false);
  const [showRetrieved, setShowRetrieved] = useState(false);

  const verified = sources.filter((source) => source.citation_status === 'verified');
  const cited = sources.filter((source) => source.citation_status === 'cited');
  const retrieved = sources.filter(
    (source) => source.citation_status !== 'verified' && source.citation_status !== 'cited',
  );
  const references = [...verified, ...cited];
  const hiddenReferences = references.length - VISIBLE_SOURCES;
  const visibleReferences = expandedReferences || hiddenReferences <= 0
    ? references
    : references.slice(0, VISIBLE_SOURCES);

  return (
    <div className="space-y-3">
      {references.length > 0 && (
        <section className="space-y-2" aria-label="Referencias de la respuesta">
          <h3 className="text-marca-400 font-bold text-[11px] tracking-wider uppercase">
            Referencias de la respuesta
            <span className="text-texto-500 font-normal ml-1.5">({references.length})</span>
          </h3>
          <p className="text-[11px] text-texto-500 leading-relaxed">
            {verified.length > 0
              ? `${verified.length} fuente(s) asociada(s) a afirmaciones con una cita literal validada por el backend.`
              : ''}
            {verified.length > 0 && cited.length > 0 ? ' ' : ''}
            {cited.length > 0
              ? `${cited.length} referencia(s) señalada(s) por el modelo; esa declaración no verifica por sí sola cada afirmación.`
              : ''}
            {verified.length > 0
              ? ' La comprobación literal es automática y orientativa; no sustituye la revisión del documento original.'
              : ''}
          </p>

          <div className="grid grid-cols-1 gap-2">
            {visibleReferences.map((source) => (
              <SourceCard key={source.id} source={source} onView={setSelected} />
            ))}
          </div>

          {hiddenReferences > 0 && (
            <button
              type="button"
              onClick={() => setExpandedReferences((value) => !value)}
              aria-expanded={expandedReferences}
              className="flex items-center gap-1 text-xs font-medium text-marca-400 hover:text-marca-300 transition-colors"
            >
              <ChevronDown className={`w-3.5 h-3.5 transition-transform ${expandedReferences ? 'rotate-180' : ''}`} />
              {expandedReferences ? 'Mostrar menos' : `Ver ${hiddenReferences} referencia${hiddenReferences > 1 ? 's' : ''} más`}
            </button>
          )}
        </section>
      )}

      {retrieved.length > 0 && (
        <section className="space-y-2" aria-label="Fragmentos recuperados no citados">
          {references.length === 0 && (
            <div>
              <h3 className="text-marca-400 font-bold text-[11px] tracking-wider uppercase">
                Documentos consultados
                <span className="text-texto-500 font-normal ml-1.5">({retrieved.length})</span>
              </h3>
              <p className="text-[11px] text-texto-500 leading-relaxed">
                No hay referencias citadas o verificadas en esta respuesta. Los siguientes fragmentos
                se recuperaron como contexto, pero no constituyen evidencia de que la documentación
                responda a la pregunta.
              </p>
            </div>
          )}

          <button
            type="button"
            onClick={() => setShowRetrieved((value) => !value)}
            aria-expanded={showRetrieved}
            className="flex items-center gap-1 text-xs font-medium text-marca-400 hover:text-marca-300 transition-colors"
          >
            <ChevronDown className={`w-3.5 h-3.5 transition-transform ${showRetrieved ? 'rotate-180' : ''}`} />
            {showRetrieved
              ? 'Ocultar fragmentos consultados'
              : `Ver ${retrieved.length} fragmento${retrieved.length > 1 ? 's' : ''} consultado${retrieved.length > 1 ? 's' : ''} no citado${retrieved.length > 1 ? 's' : ''}`}
          </button>

          {showRetrieved && (
            <div className="space-y-2">
              <p className="text-[11px] text-texto-500 leading-relaxed">
                Estos fragmentos se recuperaron y se entregaron al modelo como contexto, pero no fueron
                señalados como respaldo de la respuesta. Se conservan aquí para poder revisar qué se consultó.
              </p>
              <div className="grid grid-cols-1 gap-2">
                {retrieved.map((source) => (
                  <SourceCard key={source.id} source={source} onView={setSelected} />
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      <SourceModal source={selected} onClose={() => setSelected(null)} />
    </div>
  );
}
