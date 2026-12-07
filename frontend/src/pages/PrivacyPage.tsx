import type { ReactNode } from 'react';
import { ArrowLeft, ShieldCheck } from 'lucide-react';
import { Link } from '@/components/ui/Link';
import type { Route } from '@/router';

/** Fecha de la última revisión del texto. Cambiarla cada vez que se modifique la política. */
export const PRIVACY_UPDATED = '07/12/2026';

interface Section {
  title: string;
  body: ReactNode;
}

/**
 * Política de privacidad. Describe lo que hace de verdad el código: si cambia lo que se guarda
 * (tablas de backend/db/models.py, campos de backend/services/registro.py) hay que actualizarla.
 * También está en docs/POLITICA_PRIVACIDAD.md.
 */
const SECTIONS: Section[] = [
  {
    title: '1. Quién trata los datos',
    body: (
      <p>
        El asistente es un prototipo académico desarrollado por ARSOFT para consultar la documentación técnica del
        ThermoDrive HTM-240. Los datos los gestiona el equipo del proyecto en el servidor donde está instalada la
        aplicación. Para cualquier consulta sobre tus datos, dirígete al administrador de la aplicación.
      </p>
    ),
  },
  {
    title: '2. Qué datos se guardan',
    body: (
      <ul>
        <li>
          <strong>Cuenta:</strong> nombre de usuario, contraseña cifrada (nunca la contraseña en claro), rol, si la
          cuenta está activa y fecha de alta.
        </li>
        <li>
          <strong>Sesión:</strong> una huella cifrada del código de sesión en el servidor y el propio código en el
          almacenamiento local de tu navegador, para no pedirte la contraseña en cada visita.
        </li>
        <li>
          <strong>Conversaciones:</strong> título, preguntas, respuestas con sus referencias, versión del equipo y
          tipo de usuario elegidos, favoritos y fechas.
        </li>
        <li>
          <strong>Registro técnico de consultas:</strong> por cada pregunta, tu identificador numérico de usuario, el
          texto de la pregunta, los documentos consultados, el resultado, las alertas de seguridad y el tiempo de
          respuesta. No guarda la respuesta completa, ni contraseñas, ni códigos de sesión.
        </li>
      </ul>
    ),
  },
  {
    title: '3. Para qué se usan',
    body: (
      <ul>
        <li>Identificarte y mantener tu historial separado del de los demás usuarios.</li>
        <li>Responder a tus preguntas con la documentación técnica.</li>
        <li>Detectar errores y medir la calidad y el tiempo de las respuestas (registro técnico).</li>
      </ul>
    ),
  },
  {
    title: '4. Con quién se comparten',
    body: (
      <>
        <p>
          Para generar la respuesta, tu pregunta, los mensajes anteriores de esa misma conversación y los fragmentos
          de la documentación que se han encontrado se envían al servicio de inteligencia artificial Groq. No se envían
          tu nombre de usuario ni tu contraseña.
        </p>
        <p>
          No escribas en las preguntas datos personales ni información confidencial: no son necesarios para el
          diagnóstico técnico.
        </p>
        <p>Los datos no se venden ni se ceden a nadie más.</p>
      </>
    ),
  },
  {
    title: '5. Quién puede verlos',
    body: (
      <ul>
        <li>Solo tú puedes ver tus conversaciones: el servidor rechaza el acceso de cualquier otro usuario.</li>
        <li>
          El administrador ve la lista de cuentas (usuario, rol, estado y fecha de alta) y puede activarlas o
          desactivarlas, pero no puede leer tus conversaciones desde la aplicación.
        </li>
        <li>El registro técnico solo lo consulta el equipo del proyecto para analizar errores y calidad.</li>
      </ul>
    ),
  },
  {
    title: '6. Cuánto tiempo se conservan',
    body: (
      <ul>
        <li>Las conversaciones, hasta que las borres.</li>
        <li>
          La cuenta, mientras exista el prototipo. Una cuenta desactivada conserva sus conversaciones hasta que se
          pida su eliminación.
        </li>
        <li>
          El registro técnico de consultas se elimina al terminar el proyecto. Al ser un prototipo, este borrado no es
          automático: lo hace el equipo.
        </li>
      </ul>
    ),
  },
  {
    title: '7. Seguridad',
    body: (
      <ul>
        <li>Las contraseñas se guardan cifradas (PBKDF2-SHA256 con sal) y nunca se pueden recuperar.</li>
        <li>Solo puede haber una sesión abierta por cuenta: al entrar en otro navegador se cierra la anterior.</li>
        <li>
          <strong>Limitación del prototipo:</strong> la sesión no caduca sola. En un ordenador compartido, pulsa
          siempre «Cerrar sesión» al terminar.
        </li>
      </ul>
    ),
  },
  {
    title: '8. Tus derechos',
    body: (
      <>
        <p>Puedes:</p>
        <ul>
          <li>Borrar tus conversaciones en cualquier momento desde el historial.</li>
          <li>
            Pedir al administrador una copia de tus datos, su corrección o la eliminación de tu cuenta y de todo lo
            asociado a ella, incluidas tus líneas del registro técnico.
          </li>
        </ul>
        <p>
          Estos derechos son los que reconoce el Reglamento General de Protección de Datos (RGPD). Si consideras que no
          se han respetado, puedes reclamar ante la Agencia Española de Protección de Datos.
        </p>
      </>
    ),
  },
];

interface PrivacyPageProps {
  /** Adónde vuelve el botón «Volver»: al asistente con sesión, al inicio de sesión sin ella. */
  backTo: Route;
}

export function PrivacyPage({ backTo }: PrivacyPageProps) {
  return (
    <main className="h-screen overflow-y-auto [scrollbar-gutter:stable] bg-fondo text-texto-100">
      <article className="max-w-3xl mx-auto px-4 py-8">
        <Link
          to={backTo}
          className="inline-flex items-center gap-1.5 text-sm text-marca-400 hover:text-marca-300 hover:underline"
        >
          <ArrowLeft aria-hidden="true" className="w-4 h-4" />
          {backTo === '/' ? 'Volver al asistente' : 'Volver al inicio de sesión'}
        </Link>

        <header className="flex items-center gap-3 mt-6 mb-6">
          <div className="w-10 h-10 rounded-lg bg-marca-500/10 flex items-center justify-center flex-shrink-0">
            <ShieldCheck aria-hidden="true" className="w-5 h-5 text-marca-400" />
          </div>
          <div>
            <h1 className="text-2xl font-bold leading-tight">Política de privacidad</h1>
            <p className="text-xs text-texto-500">Última actualización: {PRIVACY_UPDATED}</p>
          </div>
        </header>

        <div className="space-y-6 text-sm text-texto-300 leading-relaxed [&_ul]:list-disc [&_ul]:pl-5 [&_ul]:space-y-1.5 [&_p+p]:mt-2 [&_p+ul]:mt-2 [&_ul+p]:mt-2 [&_strong]:text-texto-200">
          {SECTIONS.map(({ title, body }) => (
            <section key={title}>
              <h2 className="text-base font-semibold text-texto-100 mb-2">{title}</h2>
              {body}
            </section>
          ))}
        </div>
      </article>
    </main>
  );
}
