import { useState } from 'react';
import { flushSync } from 'react-dom';
import { Moon, Sun } from 'lucide-react';
import { saveTheme, withThemeTransition, type Theme } from '@/theme';

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(() =>
    document.documentElement.dataset.theme === 'light' ? 'light' : 'dark',
  );
  // El icono solo gira al pulsar, no al cargar la página.
  const [toggled, setToggled] = useState(false);
  const isLight = theme === 'light';
  const Icon = isLight ? Moon : Sun;
  const label = isLight ? 'Cambiar a tema oscuro' : 'Cambiar a tema claro';

  function toggleTheme() {
    const next = isLight ? 'dark' : 'light';
    // flushSync: el icono nuevo tiene que estar ya en pantalla cuando el navegador captura el tema nuevo.
    withThemeTransition(() => {
      saveTheme(next);
      flushSync(() => {
        setTheme(next);
        setToggled(true);
      });
    });
  }

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={label}
      title={label}
      className="btn-secundario h-9 w-9 shrink-0"
    >
      {/* key: al cambiar de tema el icono se monta de nuevo y repite su animación de entrada. */}
      <Icon key={theme} aria-hidden="true" className={`h-4 w-4 ${toggled ? 'animate-icon-swap' : ''}`} />
    </button>
  );
}
