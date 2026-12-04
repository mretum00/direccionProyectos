import { BugiaIcon } from '@/components/ui/Logo';

interface WelcomeScreenProps {
  onSuggestion: (text: string) => void;
}

const SUGGESTIONS = [
  {
    text: 'El motor se calienta y se enciende un testigo, ¿qué compruebo?',
    hint: 'Sobrecalentamiento',
  },
  {
    text: '¿Qué significa el código de avería HTM-0101?',
    hint: 'Código de avería',
  },
  {
    text: '¿Qué EPIs necesito para trabajar en el sistema de alta tensión?',
    hint: 'Seguridad',
  },
  {
    text: '¿Cuál es el intervalo de mantenimiento de mi versión?',
    hint: 'Mantenimiento',
  },
];

export function WelcomeScreen({ onSuggestion }: WelcomeScreenProps) {
  return (
    <div className="flex flex-col items-center justify-center min-h-[60vh] text-center py-12">
      <div className="relative mb-6">
        <div className="flex h-24 w-24 items-center justify-center rounded-3xl bg-panel ring-1 ring-marca-500/40 shadow-xl shadow-marca-500/20">
          <BugiaIcon className="h-[5.25rem] w-auto" />
        </div>
      </div>

      <h2 className="text-2xl font-bold text-texto mb-2">Soy BUG-IA. ¿En qué puedo ayudarte?</h2>
      <p className="text-sm text-texto-400 max-w-md mb-8">
        Consulta la documentación técnica de tu motor y obtén respuestas verificables.
      </p>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full max-w-2xl">
        {SUGGESTIONS.map(({ text, hint }) => (
          <button
            key={text}
            onClick={() => onSuggestion(text)}
            className="tarjeta-interactiva group px-4 py-3 text-left"
          >
            <p className="text-[11px] font-medium text-marca-400">{hint}</p>
            <p className="mt-1 text-sm text-texto-300 transition-colors group-hover:text-texto">{text}</p>
          </button>
        ))}
      </div>
    </div>
  );
}
