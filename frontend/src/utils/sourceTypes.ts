import { FileText, BookOpen, GitBranch, History, Shield, BookMarked, type LucideIcon } from 'lucide-react';
import type { SourceType } from '@/types/chat';

/** Etiqueta e icono (monocromo) de cada tipo de documento: fuentes citadas y lista de documentación. */
export const SOURCE_TYPES: Record<SourceType, { label: string; icon: LucideIcon }> = {
  manual: { label: 'Manual técnico', icon: FileText },
  dtc_catalog: { label: 'Catálogo DTC', icon: BookOpen },
  decision_tree: { label: 'Árbol de decisión', icon: GitBranch },
  historical_case: { label: 'Caso histórico', icon: History },
  safety_manual: { label: 'Manual de seguridad', icon: Shield },
  glossary: { label: 'Glosario', icon: BookMarked },
};
