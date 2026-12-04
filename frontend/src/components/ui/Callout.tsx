import type { ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import { TONES, type Tone } from './tones';

export type { Tone };

/** Etiqueta pequeña de estado ("Respaldado", "No localizado"...). */
export function StatusChip({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span className={`text-[10px] font-medium px-2 py-0.5 rounded-full border whitespace-nowrap ${TONES[tone].chip}`}>
      {children}
    </span>
  );
}

/** Botón de acción dentro de un aviso, con el color de su tono. */
export function CalloutButton({
  tone,
  icon: Icon,
  onClick,
  children,
}: {
  tone: Tone;
  icon?: LucideIcon;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${TONES[tone].button}`}
    >
      {Icon && <Icon className="w-3.5 h-3.5" />}
      {children}
    </button>
  );
}

interface CalloutProps {
  tone: Tone;
  icon: LucideIcon;
  title: string;
  /** Etiqueta de estado a la derecha del título. */
  chip?: ReactNode;
  children?: ReactNode;
  role?: 'alert' | 'note' | 'status';
  'aria-label'?: string;
}

/**
 * Recuadro de aviso del chat: icono y título en mayúsculas en la cabecera y el
 * contenido debajo. Todos los avisos (seguridad, aclaraciones, sin evidencia y
 * comprobaciones automáticas) lo usan para que se vean iguales.
 */
export function Callout({ tone, icon: Icon, title, chip, children, role = 'note', ...rest }: CalloutProps) {
  const styles = TONES[tone];
  return (
    <aside
      role={role}
      aria-live={role === 'alert' ? 'assertive' : undefined}
      aria-label={rest['aria-label'] ?? title}
      className={`rounded-xl border px-4 py-3 space-y-2.5 ${styles.box}`}
    >
      <div className="flex items-center gap-2">
        <Icon className={`h-4 w-4 shrink-0 ${styles.icon}`} />
        <h3 className={`text-[11px] font-semibold uppercase tracking-wider ${styles.title}`}>{title}</h3>
        {chip && <span className="ml-auto">{chip}</span>}
      </div>
      {children}
    </aside>
  );
}
