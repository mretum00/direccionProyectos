export type UserRole = 'admin' | 'user';

export interface User {
  id: number;
  username: string;
  created_at: string;
  role: UserRole;
  active: boolean;
}

/** Respuesta de POST /api/auth/login. */
export interface LoginResponse {
  token: string;
  user: User;
}
