import { useState } from 'react';
import { ChevronDown } from 'lucide-react';
import type { Source } from '@/types/chat';
import { SourceCard } from './SourceCard';
import { SourceModal } from './SourceModal';

/** Número de referencias principales visibles antes de desplegar el resto. */
const VISIBLE_SOURCES = 3;

const plural = (n: number, singular: string, plural: string) => `${n} ${n === 1 ? singular : plural}`;

/** Botón de texto para desplegar u ocultar una lista. */
function ToggleButton({ open, onClick, children }: { open: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-expanded={open}
      className="flex items-center gap-1 text-xs font-medium text-marca-400 transition-colors hover:text-marca-300"
    >
      <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? 'rotate-180' : ''}`} />
      {children}
    </button>
  );
}

// Separa las referencias relacionadas con la respuesta de los fragmentos que solo se
// recuperaron como contexto: estos siguen disponibles, pero no se mezclan con la evidencia.
export function EvidencePanel({ sources }: { sources: Source[] }) {
  const [selected, setSelected] = useState<Source | null>(null);
  const [expandedReferences, setExpandedReferences] = useState(false);
  const [showRetrieved, setShowRetrieved] = useState(false);

  const verified = sources.filter((source) => source.citation_status === 'verified');
  const references = sources.filter((source) => source.citation_status === 'verified' || source.citation_status === 'cited');
  const retrieved = sources.filter((source) => !references.includes(source));
  const hiddenReferences = references.length - VISIBLE_SOURCES;
  const visibleReferences = expandedReferences || hiddenReferences <= 0 ? references : references.slice(0, VISIBLE_SOURCES);

  return (
    <div className="space-y-3">
      {references.length > 0 && (
        <section className="space-y-2" aria-label="Referencias de la respuesta">
          <h3 className="titulo-seccion">
            Referencias <span className="font-normal normal-case tracking-normal text-texto-500">({references.length})</span>
          </h3>
          <p className="text-[11px] leading-relaxed text-texto-500">
            {verified.length > 0
              ? `${plural(verified.length, 'fuente con cita literal comprobada', 'fuentes con cita literal comprobada')}. `
              : ''}
            Contrasta siempre los datos con el documento original.
          </p>
          <div className="space-y-2">
            {visibleReferences.map((source) => (
              <SourceCard key={source.id} source={source} onView={setSelected} />
            ))}
          </div>
          {hiddenReferences > 0 && (
            <ToggleButton open={expandedReferences} onClick={() => setExpandedReferences((value) => !value)}>
              {expandedReferences ? 'Mostrar menos' : `Ver ${plural(hiddenReferences, 'referencia más', 'referencias más')}`}
            </ToggleButton>
          )}
        </section>
      )}

      {retrieved.length > 0 && (
        <section className="space-y-2" aria-label="Fragmentos recuperados no citados">
          {references.length === 0 && (
            <>
              <h3 className="titulo-seccion">
                Documentos consultados <span className="font-normal normal-case tracking-normal text-texto-500">({retrieved.length})</span>
              </h3>
              <p className="text-[11px] leading-relaxed text-texto-500">
                Ninguna fuente se ha citado como respaldo. Estos fragmentos solo se usaron como contexto.
              </p>
            </>
          )}
          <ToggleButton open={showRetrieved} onClick={() => setShowRetrieved((value) => !value)}>
            {showRetrieved
              ? 'Ocultar fragmentos no citados'
              : `Ver ${plural(retrieved.length, 'fragmento no citado', 'fragmentos no citados')}`}
          </ToggleButton>
          {showRetrieved && (
            <div className="space-y-2 animate-in">
              {retrieved.map((source) => (
                <SourceCard key={source.id} source={source} onView={setSelected} />
              ))}
            </div>
          )}
        </section>
      )}

      <SourceModal source={selected} onClose={() => setSelected(null)} />
    </div>
  );
}
