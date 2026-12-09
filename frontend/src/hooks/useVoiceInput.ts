import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, api } from '@/services/api';

/**
 * Dictado por voz: graba con el micrófono y pide al backend (POST /api/transcribe) el texto.
 * El texto no se envía solo: llega al cuadro de mensaje para que el usuario lo revise.
 */
export type VoiceState = 'idle' | 'recording' | 'transcribing';

/** La grabación se corta sola al minuto: una pregunta no necesita más. */
export const MAX_RECORDING_SECONDS = 60;

// Formatos que Whisper sabe leer, por orden de preferencia. Safari solo graba en mp4.
const MIME_TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'];

/** El navegador puede grabar audio (en Firefox, Chrome, Edge y Safari recientes; con HTTPS o en localhost). */
export const voiceInputSupported =
  typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined';

interface VoiceInputOptions {
  /** Texto reconocido (nunca vacío). */
  onText: (text: string) => void;
  onError: (title: string, description: string) => void;
}

/** Aviso según por qué no se ha podido abrir el micrófono. */
function microphoneError(error: unknown): [string, string] {
  const name = error instanceof DOMException ? error.name : '';
  if (name === 'NotAllowedError' || name === 'SecurityError') {
    return ['Sin permiso para usar el micrófono', 'Permite el acceso al micrófono en el navegador para dictar la consulta.'];
  }
  // El sistema no ofrece ningún micrófono: pasa también con el del portátil si está desactivado en Windows.
  if (name === 'NotFoundError' || name === 'OverconstrainedError') {
    return ['No hay ningún micrófono activo', 'Conecta o activa un micrófono, o escribe la consulta.'];
  }
  if (name === 'NotReadableError' || name === 'AbortError') {
    return ['No se ha podido abrir el micrófono', 'Puede que otra aplicación lo esté usando. Ciérrala e inténtalo de nuevo.'];
  }
  return ['No se ha podido usar el micrófono', 'Inténtalo de nuevo o escribe la consulta.'];
}

export function useVoiceInput({ onText, onError }: VoiceInputOptions) {
  const [state, setState] = useState<VoiceState>('idle');
  const [seconds, setSeconds] = useState(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  // Mientras el navegador pide permiso: evita abrir dos grabaciones con un doble clic.
  const startingRef = useRef(false);
  const mountedRef = useRef(false);
  // true si la grabación se descarta (Escape o se cierra el chat): al parar no se transcribe.
  const discardRef = useRef(false);
  // Momento en que empezó a grabar: el contador se calcula desde aquí, no desde que se pinta.
  const startedAtRef = useRef(0);
  // Los avisos siempre con las funciones más recientes del componente.
  const handlers = useRef({ onText, onError });
  useEffect(() => {
    handlers.current = { onText, onError };
  });

  const start = useCallback(async () => {
    if (recorderRef.current || startingRef.current) return;
    startingRef.current = true;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (error) {
      handlers.current.onError(...microphoneError(error));
      return;
    } finally {
      startingRef.current = false;
    }
    // Se cerró el chat mientras el navegador pedía permiso: no se llega a grabar.
    if (!mountedRef.current) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }

    const mimeType = MIME_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    const chunks: Blob[] = [];
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    recorder.onstop = async () => {
      // Apaga el micrófono (y el indicador de grabación del navegador).
      stream.getTracks().forEach((track) => track.stop());
      recorderRef.current = null;
      if (discardRef.current || chunks.length === 0) {
        setState('idle');
        return;
      }
      setState('transcribing');
      try {
        const audio = new Blob(chunks, { type: recorder.mimeType || mimeType || 'audio/webm' });
        const text = (await api.transcribe(audio)).trim();
        if (text) handlers.current.onText(text);
        else handlers.current.onError('No se ha entendido nada', 'Habla cerca del micrófono e inténtalo de nuevo.');
      } catch (error) {
        handlers.current.onError(
          'No se ha podido transcribir la grabación',
          error instanceof ApiError ? error.message : 'Sin conexión con el servidor.',
        );
      } finally {
        setState('idle');
      }
    };

    discardRef.current = false;
    recorderRef.current = recorder;
    recorder.start();
    startedAtRef.current = Date.now();
    setSeconds(0);
    setState('recording');
  }, []);

  /** Termina la grabación y la transcribe. */
  const stop = useCallback(() => {
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
  }, []);

  /** Termina la grabación sin transcribirla. */
  const discard = useCallback(() => {
    discardRef.current = true;
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
  }, []);

  // Contador de segundos y corte automático al llegar al máximo.
  useEffect(() => {
    if (state !== 'recording') return;
    const timer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - startedAtRef.current) / 1000);
      setSeconds(elapsed);
      if (elapsed >= MAX_RECORDING_SECONDS) recorderRef.current?.stop();
    }, 250);
    return () => clearInterval(timer);
  }, [state]);

  // Si el componente desaparece (cambio de chat o de página) mientras graba, se descarta y se apaga el micrófono.
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      discard();
    };
  }, [discard]);

  return { state, seconds, start, stop, discard };
}
