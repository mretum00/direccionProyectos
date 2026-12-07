import { useEffect, useState } from 'react';

/**
 * Router mínimo basado en la History API (sin dependencias).
 * Rutas del asistente, el acceso, el registro y la página pública de privacidad.
 */
export type Route = '/' | '/login' | '/register' | '/privacidad';

const ROUTES: Route[] = ['/', '/login', '/register', '/privacidad'];
const NAVIGATE_EVENT = 'app:navigate';

function currentRoute(): Route {
  const path = window.location.pathname.replace(/\/+$/, '') || '/';
  return (ROUTES as string[]).includes(path) ? (path as Route) : '/';
}

export function navigate(to: Route, { replace = false } = {}) {
  if (to === currentRoute()) return;
  if (replace) window.history.replaceState(null, '', to);
  else window.history.pushState(null, '', to);
  window.dispatchEvent(new Event(NAVIGATE_EVENT));
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(currentRoute);

  useEffect(() => {
    const update = () => setRoute(currentRoute());
    window.addEventListener('popstate', update);
    window.addEventListener(NAVIGATE_EVENT, update);
    return () => {
      window.removeEventListener('popstate', update);
      window.removeEventListener(NAVIGATE_EVENT, update);
    };
  }, []);

  return route;
}
