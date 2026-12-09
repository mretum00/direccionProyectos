interface PrivacyPageProps {
  signedIn: boolean;
}

export function PrivacyPage({ signedIn }: PrivacyPageProps) {
  return (
    <main className="min-h-screen bg-fondo px-4 py-10 text-texto sm:px-8">
      <article className="tarjeta mx-auto max-w-2xl space-y-5 p-6 text-sm leading-relaxed text-texto-300 sm:p-8 animate-page-in">
        <a href={signedIn ? '/' : '/login'} className="text-marca-400 underline underline-offset-2">
          {signedIn ? 'Volver al asistente' : 'Volver al acceso'}
        </a>
        <h1 className="text-2xl font-bold text-texto">Privacidad del prototipo</h1>
        <p>
          BUG-IA es el asistente del proyecto educativo ARSOFT AI para consultar documentación ficticia de ThermoDrive HTM-240.
          Usa una cuenta de prueba y evita escribir datos personales, contraseñas o claves en las consultas.
        </p>
        <section>
          <h2 className="mb-1 font-semibold text-texto">Cuenta y sesión</h2>
          <p>
            El servidor guarda tu nombre de usuario, fecha de alta, rol, estado de la cuenta y un hash de la
            contraseña para gestionar el acceso. El navegador guarda el token de sesión y los datos básicos de
            la cuenta. El servidor conserva el hash del token y su fecha de caducidad. El token vence a las 8 horas
            por defecto. También se invalida al
            cerrar sesión, iniciar otra con la misma cuenta o desactivar la cuenta.
          </p>
        </section>
        <section>
          <h2 className="mb-1 font-semibold text-texto">Conversaciones y Groq</h2>
          <p>
            El servidor guarda las preguntas, respuestas y referencias en el historial de tu cuenta. Puedes
            borrar conversaciones desde la barra lateral. Desde la aplicación, cada cuenta puede ver su propio
            historial. Cuando se usa Groq, el servidor le envía el texto de la consulta y, según el caso,
            parte del historial y fragmentos de los manuales para preparar la respuesta.
          </p>
        </section>
        <section>
          <h2 className="mb-1 font-semibold text-texto">Dictado por voz</h2>
          <p>
            El micrófono solo se activa cuando pulsas el botón de dictar, y se apaga al terminar o al cabo de un
            minuto. La grabación se envía al servidor y este la reenvía a Groq para pasarla a texto. Ni el
            navegador ni el servidor guardan el audio: solo queda el texto, y únicamente si lo envías como pregunta.
          </p>
        </section>
        <section>
          <h2 className="mb-1 font-semibold text-texto">Registro técnico y conservación</h2>
          <p>
            El servidor también registra las consultas procesadas, los identificadores de cuenta, conversación y mensaje, y datos de diagnóstico
            para revisar errores y evaluar el asistente. Este registro es aparte del historial y queda bajo el
            control de quien gestiona la instalación. Borrar una conversación solo borra su historial.
          </p>
          <p className="mt-2">
            El prototipo no aplica un plazo de borrado automático a las cuentas, conversaciones ni registros
            técnicos. La cuenta y los registros técnicos se conservan hasta que los elimina quien gestiona
            la instalación. Para pedir su eliminación, contacta con el equipo del proyecto.
          </p>
        </section>
      </article>
    </main>
  );
}
