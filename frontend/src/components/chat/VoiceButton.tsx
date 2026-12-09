import { useEffect, useRef, useState } from 'react';
import { Mic, Square } from 'lucide-react';
import { ApiError, api } from '@/services/api';

interface VoiceButtonProps {
  /** Entrega el texto transcrito al componente que contiene el cuadro del chat. */
  onTranscript: (text: string) => void;
}

type Estado = 'listo' | 'abriendo' | 'grabando' | 'transcribiendo';

/** La grabación se corta sola al minuto: una pregunta no necesita más y así no supera el límite del backend. */
const MAX_SEGUNDOS = 60;
/** Tiempo que se ve un error antes de desaparecer. */
const ERROR_MS = 6000;

/** Los errores del micrófono llegan del navegador en inglés ("Requested device not found"): se traducen por tipo. */
function errorDeMicrofono(err: unknown): string {
  const nombre = err instanceof DOMException ? err.name : '';
  if (nombre === 'NotAllowedError' || nombre === 'SecurityError') return 'Permite el acceso al micrófono para dictar.';
  if (nombre === 'NotFoundError' || nombre === 'OverconstrainedError') return 'No hay ningún micrófono activo.';
  if (nombre === 'NotReadableError' || nombre === 'AbortError') return 'El micrófono está ocupado por otra aplicación.';
  // Errores propios (navegador sin grabación, formato no admitido): ya están en español.
  if (err instanceof Error && !(err instanceof DOMException)) return err.message;
  return 'No se pudo abrir el micrófono.';
}

export function VoiceButton({ onTranscript }: VoiceButtonProps) {
  // El estado controla el icono, el mensaje visible y cuándo se puede pulsar el botón.
  const [estado, setEstado] = useState<Estado>('listo');
  const [error, setError] = useState('');

  // Las referencias permiten que el segundo clic acceda a la grabación del primero.
  const grabador = useRef<MediaRecorder | null>(null);
  const solicitud = useRef<AbortController | null>(null);
  const limite = useRef<ReturnType<typeof setTimeout>>();

  // El error se ve unos segundos y desaparece: no se queda en el cuadro del chat hasta el siguiente clic.
  useEffect(() => {
    if (!error) return;
    const temporizador = setTimeout(() => setError(''), ERROR_MS);
    return () => clearTimeout(temporizador);
  }, [error]);

  // Si el botón desaparece del chat, libera el micrófono y cancela el envío pendiente.
  useEffect(() => {
    return () => {
      solicitud.current?.abort();
      clearTimeout(limite.current);

      const recorder = grabador.current;
      if (recorder?.state === 'recording') recorder.stop();
      recorder?.stream.getTracks().forEach(pista => pista.stop());
    };
  }, []);

  async function pulsarMicrofono() {
    // Segundo clic: al detener la grabación, el navegador ejecutará recorder.onstop.
    if (grabador.current?.state === 'recording') {
      grabador.current.stop();
      return;
    }

    // Evita abrir otra grabación mientras se pide permiso o se transcribe el audio.
    if (solicitud.current) return;

    const control = new AbortController();
    solicitud.current = control;
    setError('');
    setEstado('abriendo');

    let microfono: MediaStream | undefined;

    // Tanto al terminar como al fallar, hay que soltar el micrófono y permitir otro dictado.
    function terminar() {
      clearTimeout(limite.current);
      microfono?.getTracks().forEach(pista => pista.stop());
      grabador.current = null;
      solicitud.current = null;
      if (!control.signal.aborted) setEstado('listo');
    }

    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
        throw new Error('El navegador no permite grabar audio en esta página.');
      }

      // Elige un formato que puedan manejar tanto el navegador como nuestro backend.
      const formato = ['audio/webm', 'audio/mp4'].find(tipo =>
        MediaRecorder.isTypeSupported(tipo)
      );
      if (!formato) {
        throw new Error('El navegador no admite un formato de audio compatible.');
      }

      // Primer clic: pide permiso al usuario y obtiene el sonido del micrófono.
      microfono = await navigator.mediaDevices.getUserMedia({ audio: true });

      // El usuario podría haber salido del chat mientras estaba abierto el aviso de permiso.
      if (control.signal.aborted) {
        terminar();
        return;
      }

      const recorder = new MediaRecorder(microfono, { mimeType: formato });
      grabador.current = recorder;
      const partes: Blob[] = [];

      // El navegador entrega el audio en fragmentos. Los guardamos para formar un archivo.
      recorder.ondataavailable = evento => {
        if (evento.data.size > 0) partes.push(evento.data);
      };

      recorder.onerror = () => {
        // Si falla el micrófono, evita enviar una grabación incompleta.
        recorder.onstop = null;
        if (!control.signal.aborted) {
          setError('Ha fallado la grabación. Inténtalo otra vez.');
        }
        terminar();
      };

      // Se ejecuta tras el segundo clic, cuando ya ha llegado el último fragmento.
      recorder.onstop = async () => {
        // Ya tenemos el audio. Podemos liberar el micrófono mientras responde el servidor.
        microfono?.getTracks().forEach(pista => pista.stop());
        if (control.signal.aborted) return;

        setEstado('transcribiendo');

        try {
          const extension = formato === 'audio/mp4' ? 'mp4' : 'webm';
          const archivo = new File(partes, `dictado.${extension}`, { type: formato });

          // api.ts envía el archivo a FastAPI y el backend pide la transcripción a Groq.
          const respuesta = await api.transcribirAudio(archivo, control.signal);

          // MessageInput recibirá el texto para que el usuario pueda revisarlo antes de enviar.
          if (!control.signal.aborted) onTranscript(respuesta.text);
        } catch (err) {
          if (!control.signal.aborted) {
            // ApiError trae el mensaje del backend; si no hay respuesta, fetch falla con "Failed to fetch" (en inglés).
            setError(err instanceof ApiError ? err.message : 'Sin conexión con el servidor. Inténtalo de nuevo.');
          }
        } finally {
          terminar();
        }
      };

      // Empieza a grabar una vez preparados los eventos que recogerán el audio.
      recorder.start();
      setEstado('grabando');
      // Si nadie la detiene (por ejemplo, se olvida pulsada), la grabación se corta sola y se transcribe.
      limite.current = setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop();
      }, MAX_SEGUNDOS * 1000);
    } catch (err) {
      if (!control.signal.aborted) setError(errorDeMicrofono(err));
      terminar();
    }
  }

  // Mientras se graba, el micrófono cambia a un cuadrado para indicar cómo detenerlo.
  const grabando = estado === 'grabando';
  const etiqueta = grabando ? 'Terminar dictado' : 'Dictar mensaje';

  const mensaje = error || (grabando && 'Grabando…') || (estado === 'transcribiendo' && 'Transcribiendo…') || '';

  return (
    <div className="flex-shrink-0">
      <button
        type="button"
        onClick={pulsarMicrofono}
        disabled={estado === 'abriendo' || estado === 'transcribiendo'}
        title={etiqueta}
        aria-label={etiqueta}
        className="flex h-8 w-8 items-center justify-center rounded-lg text-texto-200 hover:bg-contraste/10 disabled:opacity-50"
      >
        {grabando ? <Square size={16} /> : <Mic size={16} />}
      </button>

      {/* role="status" permite que un lector de pantalla anuncie el estado del dictado. Flota encima del cuadro
          del chat (MessageInput lo marca como relative) para no estrecharlo ni tapar lo escrito; vacío, solo
          existe para el lector de pantalla. */}
      <span
        role="status"
        className={
          mensaje
            ? 'absolute bottom-full right-0 mb-2 w-max max-w-[16rem] rounded-lg border border-contraste/10 bg-tarjeta px-2.5 py-1.5 text-xs text-texto-200 shadow-lg animate-pop-in'
            : 'sr-only'
        }
      >
        {mensaje}
      </span>
    </div>
  );
}