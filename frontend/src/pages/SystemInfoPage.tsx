import { useCallback, useEffect, useState } from 'react';
import { Cpu, Info, Layers, RefreshCw } from 'lucide-react';
import { config } from '@/config';
import { ApiError, api } from '@/services/api';
import { ENGINE_NAME } from '@/types/engine';
import { InfoRow, PageLayout } from '@/components/ui/PageLayout';

/** Resultado de comprobar si el backend responde. */
type BackendCheck =
  | { state: 'checking' }
  | { state: 'online'; ms: number; versions: string[] }
  | { state: 'offline'; reason: string };

/**
 * Pide GET /api/versions (pública y ligera, la misma que usa el healthcheck de Docker):
 * si contesta, el backend está en marcha. Mide además el tiempo de respuesta.
 */
async function checkBackend(): Promise<BackendCheck> {
  // Sin URL la petición iría al propio servidor del frontend: no hay nada que comprobar.
  if (!config.apiUrl) return { state: 'offline', reason: 'No configurado' };
  const start = performance.now();
  try {
    const versions = await api.listVersions();
    return { state: 'online', ms: Math.round(performance.now() - start), versions };
  } catch (e) {
    // ApiError: el servidor contesta pero con un error. Cualquier otro: no hay conexión.
    return { state: 'offline', reason: e instanceof ApiError ? `Error ${e.status}` : 'Sin respuesta' };
  }
}

interface Badge {
  text: string;
  className: string;
}

function backendBadge(check: BackendCheck): Badge {
  switch (check.state) {
    case 'checking':
      return { text: 'Comprobando…', className: 'insignia-neutra' };
    case 'online':
      return { text: `Conectado · ${check.ms} ms`, className: 'insignia-exito' };
    case 'offline':
      return { text: check.reason, className: 'insignia-peligro' };
  }
}

/** Las versiones salen de la misma comprobación: si el backend no responde, no se sabe cuáles hay. */
function versionsBadge(check: BackendCheck): Badge {
  if (check.state === 'online') {
    return { text: check.versions.join(' · ') || 'Ninguna', className: 'insignia-exito' };
  }
  return { text: check.state === 'checking' ? '…' : 'No disponibles', className: 'insignia-neutra' };
}

/** Información de solo lectura sobre la instalación (no hay nada que configurar aquí). */
export function SystemInfoPage() {
  const [check, setCheck] = useState<BackendCheck>({ state: 'checking' });

  const runCheck = useCallback(async () => {
    setCheck({ state: 'checking' });
    setCheck(await checkBackend());
  }, []);

  // La comprobación se hace cada vez que se abre la página.
  useEffect(() => {
    void runCheck();
  }, [runCheck]);

  const rows = [
    {
      icon: Cpu,
      title: 'Backend',
      detail: `${config.apiUrl || 'Sin URL'} · VITE_API_URL en el .env`,
      badge: backendBadge(check),
      // Anuncia el resultado a los lectores de pantalla cuando termina la comprobación.
      live: true,
    },
    {
      icon: Layers,
      title: 'Versiones disponibles',
      detail: `Versiones de ${ENGINE_NAME} que cubre la documentación (las indica el backend)`,
      badge: versionsBadge(check),
      live: false,
    },
  ];

  const recheck = (
    <button
      onClick={() => void runCheck()}
      disabled={check.state === 'checking'}
      className="btn-secundario flex-shrink-0 px-3 py-1.5 text-xs"
      title="Volver a comprobar la conexión con el backend"
    >
      <RefreshCw className={`w-3.5 h-3.5 ${check.state === 'checking' ? 'animate-spin' : ''}`} />
      <span className="hidden sm:inline">Comprobar</span>
    </button>
  );

  return (
    <PageLayout icon={Info} title="Información del sistema" subtitle="Estado de la instalación" actions={recheck}>
      <div className="grid grid-cols-1 gap-2">
        {rows.map(({ icon, title, detail, badge, live }) => (
          <div key={title} className="tarjeta fila">
            <InfoRow
              icon={icon}
              title={title}
              detail={detail}
              badge={
                <span
                  role={live ? 'status' : undefined}
                  className={`${badge.className} flex-shrink-0 max-w-[50%] truncate`}
                  title={badge.text}
                >
                  {badge.text}
                </span>
              }
            />
          </div>
        ))}
      </div>

      <div className="alerta-info mt-4 rounded-lg p-3 text-xs">
        <Info className="w-4 h-4 flex-shrink-0 mt-px" />
        <p className="text-texto-400">
          Al abrir esta página se comprueba que el backend responde (<code className="text-marca-400">GET /api/versions</code>).
          La URL sale de <code className="text-marca-400">VITE_API_URL</code>, en el archivo{' '}
          <code className="text-marca-400">.env</code> de la raíz del repositorio: para cambiarla, edítalo y reinicia
          el frontend. Las versiones están definidas en el backend (<code className="text-marca-400">ENGINE_VERSIONS</code>{' '}
          en <code className="text-marca-400">backend/config.py</code>).
        </p>
      </div>
      <p className="mt-4 text-sm">
        <a href="/privacidad" className="text-marca-400 underline underline-offset-2">Privacidad del prototipo</a>
      </p>
    </PageLayout>
  );
}
