import { useEffect, useRef, useState } from 'react';
import { Loader2, Mic, Send, Square } from 'lucide-react';
import { useVoiceInput, voiceInputSupported } from '@/hooks/useVoiceInput';
import { useToast } from '@/useToast';

const MAX_TEXTAREA_HEIGHT_PX = 120;

interface MessageInputProps {
  /** false mientras falte versión o tipo de usuario: el placeholder lo indica y enviar abre el selector. */
  ready: boolean;
  /** Hay una consulta en curso en ESTA conversación: se muestra el botón de cancelar. */
  loading: boolean;
  /** Hay una consulta en curso en OTRA conversación: no se puede enviar hasta que termine. */
  blocked?: boolean;
  /** Devuelve false si no se ha enviado (el texto se conserva). */
  onSend: (text: string) => boolean;
  onCancel: () => void;
}

/** "0:07": tiempo de grabación. */
const formatSeconds = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

export function MessageInput({ ready, loading, blocked = false, onSend, onCancel }: MessageInputProps) {
  const [text, setText] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const toast = useToast();

  // Dictado: el texto se añade a lo que ya hubiera escrito, para revisarlo antes de enviar.
  const voice = useVoiceInput({
    onText: (spoken) => {
      setText((prev) => (prev.trim() ? `${prev.trimEnd()} ${spoken}` : spoken));
      textareaRef.current?.focus();
    },
    onError: (title, description) => toast.show({ tone: 'aviso', title, description }),
  });
  const dictating = voice.state !== 'idle';

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, MAX_TEXTAREA_HEIGHT_PX)}px`;
  }, [text]);

  // Al terminar la consulta, devuelve el foco para poder seguir escribiendo.
  useEffect(() => {
    if (!loading) textareaRef.current?.focus();
  }, [loading]);

  function handleSubmit() {
    const trimmed = text.trim();
    if (!trimmed || loading || blocked || dictating) return;
    if (onSend(trimmed)) setText('');
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  }

  // Escape descarta la grabación, esté el foco en el cuadro de texto o en el botón del micrófono.
  function handleContainerKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Escape' && voice.state === 'recording') {
      e.preventDefault();
      voice.discard();
    }
  }

  const placeholder =
    voice.state === 'recording'
      ? 'Escuchando… (Esc para descartar)'
      : voice.state === 'transcribing'
        ? 'Transcribiendo…'
        : blocked
          ? 'Espera a que termine la consulta de otra conversación…'
          : ready
            ? 'Escribe o dicta tu consulta técnica…'
            : 'Elige versión y tipo de usuario para empezar…';

  return (
    <div className="flex-shrink-0 border-t border-contraste/5 bg-panel/80 backdrop-blur-sm px-4 py-3">
      <div className="max-w-3xl mx-auto">
        <div
          onKeyDown={handleContainerKeyDown}
          className="flex items-end gap-2 bg-tarjeta border border-contraste/10 rounded-xl px-3 py-2 focus-within:border-marca-500/30 transition-colors"
        >
          <textarea
            ref={textareaRef}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            rows={1}
            readOnly={loading || dictating}
            className="flex-1 bg-transparent text-sm leading-5 py-1.5 text-texto placeholder-texto-500 outline-none resize-none read-only:opacity-50"
          />

          {voice.state === 'recording' && (
            <span className="flex h-8 flex-shrink-0 items-center gap-1.5 text-xs tabular-nums text-peligro-400">
              <span aria-hidden="true" className="h-2 w-2 rounded-full bg-peligro-500 motion-safe:animate-pulse" />
              {formatSeconds(voice.seconds)}
            </span>
          )}

          {/* Estado del dictado para lectores de pantalla. */}
          <span className="sr-only" aria-live="polite">
            {voice.state === 'recording'
              ? 'Grabando. Pulsa Terminar de dictar o Escape para descartar.'
              : voice.state === 'transcribing'
                ? 'Transcribiendo la grabación.'
                : ''}
          </span>

          {loading ? (
            <button
              type="button"
              onClick={onCancel}
              title="Cancelar consulta"
              aria-label="Cancelar consulta"
              className="flex items-center justify-center w-8 h-8 rounded-lg bg-contraste/10 text-texto-200 hover:bg-contraste/20 transition-colors flex-shrink-0"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
            </button>
          ) : (
            <>
              {voiceInputSupported && <VoiceButton voice={voice} />}
              <button
                type="button"
                onClick={handleSubmit}
                disabled={!text.trim() || blocked || dictating}
                aria-label="Enviar consulta"
                className="btn-primario w-8 h-8 flex-shrink-0 shadow-none"
              >
                <Send className="w-4 h-4" />
              </button>
            </>
          )}
        </div>
        <p className="text-[11px] text-texto-600 text-center mt-1.5">
          Enter para enviar · Shift+Enter para salto de línea
          {voiceInputSupported && ' · Micrófono para dictar'}
        </p>
      </div>
    </div>
  );
}

/** Micrófono: empieza a grabar; mientras graba, termina; mientras transcribe, espera. */
function VoiceButton({ voice }: { voice: ReturnType<typeof useVoiceInput> }) {
  if (voice.state === 'transcribing') {
    return (
      <button type="button" disabled aria-label="Transcribiendo la grabación" className="btn-secundario w-8 h-8 flex-shrink-0">
        <Loader2 className="w-4 h-4 animate-spin" />
      </button>
    );
  }
  if (voice.state === 'recording') {
    return (
      <button
        type="button"
        onClick={voice.stop}
        title="Terminar y pasar a texto"
        aria-label="Terminar de dictar"
        className="btn w-8 h-8 flex-shrink-0 bg-peligro-500/15 text-peligro-400 hover:bg-peligro-500/25"
      >
        <Square className="w-3.5 h-3.5 fill-current" />
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={() => void voice.start()}
      title="Dictar la consulta por voz"
      aria-label="Dictar la consulta por voz"
      className="btn-secundario w-8 h-8 flex-shrink-0"
    >
      <Mic className="w-4 h-4" />
    </button>
  );
}
