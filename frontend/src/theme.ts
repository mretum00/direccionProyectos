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
  const favicon = document.querySelector<HTMLLinkElement>('#app-favicon');
  if (favicon) favicon.href = `${import.meta.env.BASE_URL}bug-ia-${theme}.png`;
}

export function saveTheme(theme: Theme): void {
  applyTheme(theme);
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // El selector sigue funcionando aunque el navegador bloquee el almacenamiento.
  }
}
