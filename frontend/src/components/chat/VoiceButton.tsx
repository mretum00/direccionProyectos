import { useEffect, useRef, useState } from 'react';
import { Mic, Square } from 'lucide-react';
import { api } from '@/services/api';

interface VoiceButtonProps {
  /** Entrega el texto transcrito al componente que contiene el cuadro del chat. */
  onTranscript: (text: string) => void;
}

type Estado = 'listo' | 'abriendo' | 'grabando' | 'transcribiendo';

export function VoiceButton({ onTranscript }: VoiceButtonProps) {
  // El estado controla el icono, el mensaje visible y cuándo se puede pulsar el botón.
  const [estado, setEstado] = useState<Estado>('listo');
  const [error, setError] = useState('');

  // Las referencias permiten que el segundo clic acceda a la grabación del primero.
  const grabador = useRef<MediaRecorder | null>(null);
  const solicitud = useRef<AbortController | null>(null);

  // Si el botón desaparece del chat, libera el micrófono y cancela el envío pendiente.
  useEffect(() => {
    return () => {
      solicitud.current?.abort();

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
            setError(err instanceof Error ? err.message : 'No se pudo transcribir el audio.');
          }
        } finally {
          terminar();
        }
      };

      // Empieza a grabar una vez preparados los eventos que recogerán el audio.
      recorder.start();
      setEstado('grabando');
    } catch (err) {
      if (!control.signal.aborted) {
        if (err instanceof DOMException && err.name === 'NotAllowedError') {
          setError('Permite el acceso al micrófono para dictar.');
        } else {
          setError(err instanceof Error ? err.message : 'No se pudo abrir el micrófono.');
        }
      }
      terminar();
    }
  }

  // Mientras se graba, el micrófono cambia a un cuadrado para indicar cómo detenerlo.
  const grabando = estado === 'grabando';
  const etiqueta = grabando ? 'Terminar dictado' : 'Dictar mensaje';

  return (
    <div className="flex flex-col items-center">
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

      {/* role="status" permite que un lector de pantalla anuncie el estado del dictado. */}
      <span role="status" className="text-xs text-texto-500">
        {error || (grabando && 'Grabando…') || (estado === 'transcribiendo' && 'Transcribiendo…')}
      </span>
    </div>
  );
}