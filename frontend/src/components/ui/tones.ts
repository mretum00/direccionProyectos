/**
 * Tonos comunes a todos los avisos del chat. Siempre significan lo mismo:
 * - info:    el asistente necesita algo del usuario (aclaraciones).
 * - success: comprobación superada.
 * - warning: respuesta limitada o sin evidencia suficiente.
 * - danger:  riesgo para la seguridad o información contradictoria.
 */
export type Tone = 'info' | 'success' | 'warning' | 'danger';

export const TONES: Record<Tone, { box: string; icon: string; title: string; chip: string; button: string }> = {
  info: {
    box: 'border-marca-500/30 bg-marca-500/5',
    icon: 'text-marca-400',
    title: 'text-marca-300',
    chip: 'text-marca-300 bg-marca-500/10 border-marca-500/20',
    button: 'bg-marca-500/15 text-marca-300 hover:bg-marca-500/25',
  },
  success: {
    box: 'border-exito-500/25 bg-exito-500/5',
    icon: 'text-exito-400',
    title: 'text-exito-300',
    chip: 'text-exito-300 bg-exito-500/10 border-exito-500/20',
    button: 'bg-exito-500/15 text-exito-300 hover:bg-exito-500/25',
  },
  warning: {
    box: 'border-aviso-500/30 bg-aviso-500/5',
    icon: 'text-aviso-400',
    title: 'text-aviso-300',
    chip: 'text-aviso-300 bg-aviso-500/10 border-aviso-500/20',
    button: 'bg-aviso-500/15 text-aviso-300 hover:bg-aviso-500/25',
  },
  danger: {
    box: 'border-peligro-500/40 bg-peligro-500/10',
    icon: 'text-peligro-400',
    title: 'text-peligro-300',
    chip: 'text-peligro-300 bg-peligro-500/10 border-peligro-500/20',
    button: 'bg-peligro-500/15 text-peligro-300 hover:bg-peligro-500/25',
  },
};
