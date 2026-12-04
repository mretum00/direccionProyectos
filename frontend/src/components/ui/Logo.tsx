/** Icono de BUG-IA: una bujía con cara de robot (juego de palabras con «bujía»). */
/** El SVG está ajustado al dibujo (más alto que ancho): basta con fijar la altura. */
export function BugiaIcon({ className = 'h-10 w-auto' }: { className?: string }) {
  return <img src="/logo-bugia.svg" alt="" aria-hidden="true" className={`flex-shrink-0 ${className}`} />;
}

/** Marca de la aplicación: logo de ARSOFT y el asistente BUG-IA. */
export function Logo() {
  return (
    <div className="flex items-center gap-3">
      <img src="/logo-arsoft.png" alt="ARSOFT" className="h-9 w-auto flex-shrink-0" />
      <div className="h-7 w-px bg-contraste/10" aria-hidden="true" />
      <div className="flex items-center gap-2.5">
        <BugiaIcon className="h-11 w-auto" />
        <div className="leading-tight">
          <div className="text-sm font-bold tracking-wider text-marca-400">BUG-IA</div>
          <div className="text-[11px] text-texto-400 tracking-wide">Asistente técnico</div>
        </div>
      </div>
    </div>
  );
}
