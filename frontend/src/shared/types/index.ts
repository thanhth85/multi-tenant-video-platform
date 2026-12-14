export type Role = 'viewer' | 'operator' | 'manager' | 'billing';
export type Session = { tenantId: string; token: string; role: Role; subject: string; revision: number; refresh: () => void; notify: (message: string) => void };
export type StreamState = 'idle' | 'connecting' | 'playing' | 'reconnecting' | 'offline' | 'error';
