import type { Config } from '../api/client';

export type AccessSession = { accessToken: string; refreshToken: string; expiresAt: number };

export function sessionFromToken(result: { access_token: string; refresh_token?: string; expires_in?: number },
  previousRefresh = ''): AccessSession {
  return { accessToken: result.access_token, refreshToken: result.refresh_token || previousRefresh,
    expiresAt: Date.now() + (result.expires_in ?? 300) * 1000 };
}

export async function refreshAccess(config: Config, refreshToken: string): Promise<AccessSession> {
  const response = await fetch(`${config.issuer}/protocol/openid-connect/token`, {
    method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ grant_type: 'refresh_token', client_id: config.client_id,
      refresh_token: refreshToken }),
  });
  if (!response.ok) throw new Error('Sign-in expired. Sign in again.');
  return sessionFromToken(await response.json(), refreshToken);
}
