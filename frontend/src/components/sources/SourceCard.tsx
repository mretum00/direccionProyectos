import { ChevronRight } from 'lucide-react';
import type { Source } from '@/types/chat';
import { SOURCE_TYPES } from '@/utils/sourceTypes';

interface SourceCardProps {
  source: Source;
  onView: (source: Source) => void;
}

const CITATION_STATUS: Record<NonNullable<Source['citation_status']>, { label: string; className: string; title: string }> = {
  verified: {
    label: 'Cita comprobada',
    className: 'insignia-exito',
    title: 'La afirmación asociada tiene una cita literal localizada y validada por el backend',
  },
  cited: {
    label: 'Citada por el modelo',
    className: 'insignia-neutra',
    title: 'El modelo la ha señalado como respaldo; esa declaración no valida por sí sola la afirmación',
  },
  retrieved: {
    label: 'Recuperada',
    className: 'insignia-neutra',
    title: 'Fragmento recuperado y entregado al modelo, pero no citado como respaldo',
  },
};

export function SourceCard({ source, onView }: SourceCardProps) {
  const type = SOURCE_TYPES[source.source_type] ?? SOURCE_TYPES.manual;
  const status = CITATION_STATUS[source.citation_status ?? 'retrieved'] ?? CITATION_STATUS.retrieved;
  // Los fragmentos vienen con viñetas (•) pegadas: en la ficha se leen mejor como una sola línea.
  const excerpt = source.excerpt?.replace(/\s*•\s*/g, ' · ').replace(/^\s*·\s*/, '');
  const meta = [type.label, source.section, source.page !== undefined && `pág. ${source.page}`, source.engine_version]
    .filter(Boolean)
    .join(' · ');

  return (
    <button
      type="button"
      onClick={() => onView(source)}
      title="Ver detalle de la fuente"
      className="group flex w-full items-start gap-3 rounded-lg border border-contraste/5 bg-elevado px-4 py-3 text-left transition-colors hover:border-marca-500/30"
    >
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-xs font-medium text-texto-200">{source.document}</span>
          <span className={`${status.className} flex-shrink-0 px-1.5 py-0.5 text-[10px]`} title={status.title}>
            {status.label}
          </span>
        </div>
        <p className="text-[11px] text-texto-500">{meta}</p>
        {excerpt && <p className="line-clamp-2 text-xs text-texto-400">{excerpt}</p>}
      </div>
      <ChevronRight className="mt-0.5 h-4 w-4 flex-shrink-0 text-texto-600 transition-colors group-hover:text-marca-400" />
    </button>
  );
}
