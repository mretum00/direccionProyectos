
import { useEffect } from 'react';
import App from './App.tsx';
import { useAuth } from './useAuth';
import { LoginPage } from './pages/LoginPage.tsx';
import { PrivacyPage } from './pages/PrivacyPage.tsx';
import { navigate, useRoute } from './router';

/**
 * Elige la vista según la URL y la sesión:
 * - Sin sesión, las páginas públicas son /login, /register y /privacidad.
 * - Con sesión, /login y /register llevan al asistente (/).
 */
function Root() {
  const route = useRoute();
  const { status, user, login, register } = useAuth();
  const isAuthPage = route === '/login' || route === '/register';

  useEffect(() => {
    if (status === 'anonymous' && route === '/') {
      navigate('/login', { replace: true });
    }

    if (status === 'authenticated' && isAuthPage) {
      navigate('/', { replace: true });
    }
  }, [status, route, isAuthPage]);

  if (route === '/privacidad') {
    return <PrivacyPage signedIn={status === 'authenticated'} />;
  }

  if (status === 'checking') {
    return <div className="min-h-screen bg-fondo" aria-busy="true" />;
  }

  if (status === 'authenticated' && user && !isAuthPage) {
    return <App key={user.id} />;
  }

  return (
    <LoginPage
      mode={route === '/register' ? 'register' : 'login'}
      onLogin={login}
      onRegister={register}
    />
  );
}

export default Root;
