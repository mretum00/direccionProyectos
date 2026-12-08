export type Theme = 'dark' | 'light';

const STORAGE_KEY = 'bug-ia-theme';

export function readTheme(): Theme {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'light' ? 'light' : 'dark';
  } catch {
    return 'dark';
  }
}

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
}

// TypeScript 5.5 aún no incluye la View Transitions API en sus tipos del DOM.
type DocumentWithTransitions = Document & { startViewTransition?: (update: () => void) => unknown };

/**
 * Aplica un cambio de tema con un fundido de toda la página. Si el navegador no tiene View Transitions
 * o el usuario ha pedido reducir el movimiento, el cambio es inmediato.
 * `update` debe dejar el DOM ya cambiado al terminar (en React, con flushSync).
 */
export function withThemeTransition(update: () => void): void {
  const doc = document as DocumentWithTransitions;
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!doc.startViewTransition || reduceMotion) {
    update();
    return;
  }
  doc.startViewTransition(update);
}

export function saveTheme(theme: Theme): void {
  applyTheme(theme);
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // El selector sigue funcionando aunque el navegador bloquee el almacenamiento.
  }
}
