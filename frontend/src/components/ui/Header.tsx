import { Menu, MessageSquare, FileText, Info, LogOut, Shield, type LucideIcon } from 'lucide-react';
import type { Page } from '@/App';
import { useAuth } from '@/useAuth';
import { EngineSelector } from '@/components/engine/EngineSelector';
import { Logo } from './Logo';
import { ThemeToggle } from './ThemeToggle';

interface HeaderProps {
  page: Page;
  onPageChange: (p: Page) => void;
  onMenuClick: () => void;
}

const NAV_ITEMS: { id: Page; label: string; icon: LucideIcon }[] = [
  { id: 'chat', label: 'Chat', icon: MessageSquare },
  { id: 'documents', label: 'Documentación', icon: FileText },
  { id: 'system', label: 'Sistema', icon: Info },
];

/** Solo se muestra al rol admin. El backend también lo comprueba (403 a los demás). */
const ADMIN_ITEM: { id: Page; label: string; icon: LucideIcon } = {
  id: 'admin',
  label: 'Administración',
  icon: Shield,
};

export function Header({ page, onPageChange, onMenuClick }: HeaderProps) {
  const { user, logout } = useAuth();
  const navItems = user?.role === 'admin' ? [...NAV_ITEMS, ADMIN_ITEM] : NAV_ITEMS;

  return (
    <header className="flex items-center justify-between gap-1 px-2 sm:gap-3 sm:px-4 h-14 border-b border-contraste/5 bg-panel/80 backdrop-blur-sm flex-shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onMenuClick}
          aria-label="Abrir historial de conversaciones"
          title="Historial de conversaciones"
          className="lg:hidden p-1.5 rounded-md hover:bg-contraste/5 text-texto-400 transition motion-safe:active:scale-90"
        >
          <Menu className="w-5 h-5" />
        </button>
        {/* En pantallas grandes el logo ya está en la barra lateral. */}
        <div className="hidden sm:block lg:hidden">
          <Logo />
        </div>
      </div>

      <nav className="flex items-center gap-1">
        {navItems.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => onPageChange(id)}
            // En móvil solo se ve el icono: el nombre accesible y el tooltip indican la sección.
            aria-label={label}
            aria-current={page === id ? 'page' : undefined}
            title={label}
            className={`flex items-center gap-1.5 px-1.5 sm:px-2 md:px-3 py-1.5 rounded-md text-xs font-medium transition motion-safe:active:scale-95 ${
              page === id
                ? 'bg-marca-500/10 text-marca-400'
                : 'text-texto-400 hover:text-texto-200 hover:bg-contraste/5'
            }`}
          >
            <Icon className="w-4 h-4" />
            <span className="hidden xl:inline">{label}</span>
          </button>
        ))}
      </nav>

      <div className="flex items-center gap-1 sm:gap-2 min-w-0">
        <EngineSelector />
        <ThemeToggle />
        <div className="flex items-center gap-1 pl-1 sm:pl-2 border-l border-contraste/10">
          <span className="hidden md:inline max-w-[8rem] truncate text-xs text-texto-400" title={user?.username}>
            {user?.username}
          </span>
          <button
            onClick={() => void logout()}
            className="p-1.5 rounded-md text-texto-400 hover:text-texto-200 hover:bg-contraste/5 transition motion-safe:active:scale-90"
            aria-label="Cerrar sesión"
            title="Cerrar sesión"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
}