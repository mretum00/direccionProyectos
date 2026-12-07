const assets = import.meta.env.BASE_URL;

export function Logo() {
  return (
    <div className="flex items-center gap-2">
      <img src={`${assets}bug-ia-dark.png`} alt="" className="logo-oscuro h-10 w-10 shrink-0 object-contain" />
      <img src={`${assets}bug-ia-light.png`} alt="" className="logo-claro h-10 w-10 shrink-0 object-contain" />
      <div className="leading-tight">
        <div className="whitespace-nowrap text-sm font-bold tracking-wider text-texto">BUG-IA</div>
        <div className="whitespace-nowrap text-[11px] tracking-wide text-texto-400">ThermoDrive HTM-240</div>
      </div>
    </div>
  );
}
