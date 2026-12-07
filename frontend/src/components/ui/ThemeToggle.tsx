import { useState } from 'react';
import { Moon, Sun } from 'lucide-react';
import { saveTheme, type Theme } from '@/theme';

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(() =>
    document.documentElement.dataset.theme === 'light' ? 'light' : 'dark',
  );
  const isLight = theme === 'light';
  const Icon = isLight ? Moon : Sun;
  const label = isLight ? 'Cambiar a tema oscuro' : 'Cambiar a tema claro';

  function toggleTheme() {
    const next = isLight ? 'dark' : 'light';
    saveTheme(next);
    setTheme(next);
  }

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={label}
      title={label}
      className="btn-secundario h-9 w-9 shrink-0"
    >
      <Icon aria-hidden="true" className="h-4 w-4" />
    </button>
  );
}
