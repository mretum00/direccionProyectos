import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  Loader2,
  RefreshCw,
  Shield,
  ShieldCheck,
  ShieldOff,
  User as UserIcon,
  UserCheck,
  UserX,
  Users,
} from 'lucide-react';

import { InfoRow, PageLayout } from '@/components/ui/PageLayout';
import { ApiError, api } from '@/services/api';
import { useToast } from '@/useToast';
import type { User, UserRole } from '@/types/user';

/** Gestión de cuentas. Solo la ve el rol admin; el backend también lo exige (403 a los demás). */
export function AdminPage({ currentUserId }: { currentUserId: number }) {
  const toast = useToast();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [available, setAvailable] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setUsers(await api.listUsers());
      setAvailable(true);
    } catch {
      setAvailable(false);
      toast.show({
        tone: 'peligro',
        title: 'No se han podido cargar las cuentas',
        description: 'Comprueba que el backend está en marcha y vuelve a intentarlo.',
      });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const change = async (target: User, changes: { role?: UserRole; active?: boolean }) => {
    setBusyId(target.id);
    try {
      const updated = await api.updateUser(target.id, changes);
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      toast.show({
        tone: 'exito',
        title: 'Cuenta actualizada',
        description: `Se han guardado los cambios de ${updated.username}.`,
      });
    } catch (e) {
      toast.show({
        tone: 'peligro',
        title: 'No se ha podido actualizar la cuenta',
        description: e instanceof ApiError ? e.message : 'Sin conexión con el servidor.',
      });
    } finally {
      setBusyId(null);
    }
  };

  const refresh = (
    <button
      onClick={() => void load()}
      disabled={loading}
      className="btn-secundario flex-shrink-0 px-3 py-1.5 text-xs"
      title="Volver a cargar las cuentas"
    >
      <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
      <span className="hidden sm:inline">Actualizar</span>
    </button>
  );

  return (
    <PageLayout
      icon={Users}
      title="Administración"
      subtitle="Cuentas de usuario, roles y acceso"
      actions={refresh}
    >
      {loading && users.length === 0 ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="w-6 h-6 text-marca-400 animate-spin" />
        </div>
      ) : !available && users.length === 0 ? (
        <div className="text-center py-12">
          <AlertCircle className="w-8 h-8 text-texto-600 mx-auto mb-3" />
          <p className="text-sm text-texto-400">No se han podido cargar las cuentas</p>
          <p className="text-xs text-texto-600 mt-1">Comprueba que el backend está en marcha y pulsa Actualizar</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-2">
          {users.map((u) => {
            const isMe = u.id === currentUserId;
            const busy = busyId === u.id;
            const isAdmin = u.role === 'admin';
            return (
              <div
                key={u.id}
                className="tarjeta fila flex-wrap sm:flex-nowrap [&>div:last-child]:hidden sm:[&>div:last-child]:block"
              >
                <InfoRow
                  icon={isAdmin ? ShieldCheck : UserIcon}
                  title={u.username}
                  detail={
                    <>
                      <span>Alta {new Date(u.created_at).toLocaleDateString('es-ES')}</span>
                      {isMe && <span className="text-marca-400">· Tu cuenta</span>}
                    </>
                  }
                  badge={
                    <div className="flex basis-full items-center gap-1.5 pl-12 sm:basis-auto sm:flex-shrink-0 sm:pl-0">
                      <span className={`${isAdmin ? 'insignia bg-marca-500/10 text-marca-400' : 'insignia-neutra'} justify-center sm:w-[6.75rem]`}>
                        {isAdmin ? 'Administrador' : 'Usuario'}
                      </span>
                      <span className={`${u.active ? 'insignia-exito' : 'insignia-peligro'} justify-center sm:w-[6.25rem]`}>
                        {u.active ? 'Activa' : 'Desactivada'}
                      </span>
                      <span className="mx-1 h-5 w-px bg-contraste/10" aria-hidden="true" />
                      <button
                        onClick={() => change(u, { role: isAdmin ? 'user' : 'admin' })}
                        disabled={isMe || busy}
                        title={isMe ? 'No puedes cambiar tu propio rol' : isAdmin ? 'Quitar admin' : 'Hacer admin'}
                        aria-label={isAdmin ? 'Quitar admin' : 'Hacer admin'}
                        className="btn-secundario justify-start px-2 py-1.5 text-xs md:w-[7.25rem]"
                      >
                        {isAdmin ? <ShieldOff className="w-4 h-4" /> : <Shield className="w-4 h-4" />}
                        <span className="hidden md:inline">{isAdmin ? 'Quitar admin' : 'Hacer admin'}</span>
                      </button>
                      <button
                        onClick={() => change(u, { active: !u.active })}
                        disabled={isMe || busy}
                        title={isMe ? 'No puedes desactivar tu propia cuenta' : u.active ? 'Desactivar' : 'Activar'}
                        aria-label={u.active ? 'Desactivar' : 'Activar'}
                        className="btn-secundario justify-start px-2 py-1.5 text-xs md:w-[6.5rem]"
                      >
                        {u.active ? <UserX className="w-4 h-4" /> : <UserCheck className="w-4 h-4" />}
                        <span className="hidden md:inline">{u.active ? 'Desactivar' : 'Activar'}</span>
                      </button>
                    </div>
                  }
                />
              </div>
            );
          })}
        </div>
      )}

      <div className="alerta-info mt-4 rounded-lg p-3 text-xs">
        <Shield className="w-4 h-4 flex-shrink-0 mt-px" />
        <p className="text-texto-400">
          Los administradores ven esta página y pueden activar o desactivar cuentas y cambiar roles. Tu propia
          cuenta no se puede modificar desde aquí. Las conversaciones de cada usuario son privadas y no se muestran.
        </p>
      </div>
    </PageLayout>
  );
}
