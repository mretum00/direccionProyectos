import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, Shield, ShieldOff, UserCheck, UserX } from 'lucide-react';

import { ApiError, api } from '@/services/api';
import { useToast } from '@/useToast';
import type { User, UserRole } from '@/types/user';

/** Gestión de cuentas. Solo la ve el rol admin; el backend también lo exige (403 a los demás). */
export function AdminPage({ currentUserId }: { currentUserId: number }) {
  const toast = useToast();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setUsers(await api.listUsers());
    } catch {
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

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-4xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-xl font-semibold text-texto-100">Administración de cuentas</h1>
            <p className="text-sm text-texto-400 mt-1">
              Activa o desactiva cuentas y gestiona quién es administrador. Las conversaciones de cada
              usuario son privadas y no se muestran aquí.
            </p>
          </div>
          <button
            onClick={() => void load()}
            disabled={loading}
            className="flex items-center gap-2 text-sm text-texto-400 hover:text-texto-100 disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Actualizar
          </button>
        </div>

        {loading && users.length === 0 ? (
          <p className="text-sm text-texto-400">Cargando cuentas…</p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-contraste/10">
            <table className="w-full text-sm">
              <thead className="text-left text-texto-400 border-b border-contraste/10">
                <tr>
                  <th className="px-4 py-3 font-medium">Usuario</th>
                  <th className="px-4 py-3 font-medium">Alta</th>
                  <th className="px-4 py-3 font-medium">Rol</th>
                  <th className="px-4 py-3 font-medium">Estado</th>
                  <th className="px-4 py-3 font-medium text-right">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const isMe = u.id === currentUserId;
                  const busy = busyId === u.id;
                  return (
                    <tr key={u.id} className="border-b border-contraste/5 last:border-0">
                      <td className="px-4 py-3 text-texto-100">
                        {u.username}
                        {isMe && <span className="ml-2 text-xs text-texto-400">(tú)</span>}
                      </td>
                      <td className="px-4 py-3 text-texto-400">
                        {new Date(u.created_at).toLocaleDateString('es-ES')}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`px-2 py-0.5 rounded text-xs ${
                            u.role === 'admin' ? 'text-marca-400 bg-marca-500/10' : 'text-texto-400 bg-texto-500/10'
                          }`}
                        >
                          {u.role === 'admin' ? 'Administrador' : 'Usuario'}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span className={u.active ? 'text-emerald-400' : 'text-red-400'}>
                          {u.active ? 'Activa' : 'Desactivada'}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-2">
                          <button
                            onClick={() => change(u, { role: u.role === 'admin' ? 'user' : 'admin' })}
                            disabled={isMe || busy}
                            title={isMe ? 'No puedes cambiar tu propio rol' : undefined}
                            className="flex items-center gap-1 px-2 py-1 rounded border border-contraste/10 text-texto-100 hover:bg-contraste/5 disabled:opacity-40 disabled:cursor-not-allowed"
                          >
                            {u.role === 'admin' ? <ShieldOff className="w-4 h-4" /> : <Shield className="w-4 h-4" />}
                            {u.role === 'admin' ? 'Quitar admin' : 'Hacer admin'}
                          </button>
                          <button
                            onClick={() => change(u, { active: !u.active })}
                            disabled={isMe || busy}
                            title={isMe ? 'No puedes desactivar tu propia cuenta' : undefined}
                            className="flex items-center gap-1 px-2 py-1 rounded border border-contraste/10 text-texto-100 hover:bg-contraste/5 disabled:opacity-40 disabled:cursor-not-allowed"
                          >
                            {u.active ? <UserX className="w-4 h-4" /> : <UserCheck className="w-4 h-4" />}
                            {u.active ? 'Desactivar' : 'Activar'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}