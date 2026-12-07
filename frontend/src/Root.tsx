
import { useEffect } from 'react';
import App from './App.tsx';
import { useAuth } from './useAuth';
import { LoginPage } from './pages/LoginPage.tsx';
import { PrivacyPage } from './pages/PrivacyPage.tsx';
import { navigate, useRoute } from './router';

/**
 * Elige la vista según la URL y la sesión:
 * - Sin sesión, solo se puede estar en /login o /register.
 * - Con sesión, /login y /register llevan al asistente (/).
 * - /privacidad se puede abrir siempre: hay que poder leerla antes de registrarse.
 */
function Root() {
  const route = useRoute();
  const { status, user, login, register } = useAuth();
  const isAuthPage = route === '/login' || route === '/register';
  const isPublicPage = route === '/privacidad';

  useEffect(() => {
    if (status === 'anonymous' && !isAuthPage && !isPublicPage) {
      navigate('/login', { replace: true });
    }

    if (status === 'authenticated' && isAuthPage) {
      navigate('/', { replace: true });
    }
  }, [status, isAuthPage, isPublicPage]);

  if (status === 'checking') {
    return <div className="min-h-screen bg-fondo" aria-busy="true" />;
  }

  if (isPublicPage) {
    return <PrivacyPage backTo={status === 'authenticated' ? '/' : '/login'} />;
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
