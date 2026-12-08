import type { Config } from '../shared/api/client';

const base64url = (bytes: Uint8Array): string =>
  btoa(String.fromCharCode(...bytes)).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');

export async function beginLogin(config: Config): Promise<void> {
  const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)));
  const challenge = base64url(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier))));
  const state = base64url(crypto.getRandomValues(new Uint8Array(24)));
  sessionStorage.setItem('oidc_verifier', verifier);
  sessionStorage.setItem('oidc_state', state);
  const url = new URL(`${config.issuer}/protocol/openid-connect/auth`);
  url.search = new URLSearchParams({ client_id: config.client_id, response_type: 'code', scope: 'openid',
    redirect_uri: `${location.origin}/`, code_challenge_method: 'S256', code_challenge: challenge, state }).toString();
  location.assign(url.href);
}

export async function completeLogin(config: Config): Promise<string | null> {
  const params = new URLSearchParams(location.search);
  if (params.has('error')) throw new Error(`Identity provider: ${params.get('error')}`);
  if (!params.has('code')) return null;
  const verifier = sessionStorage.getItem('oidc_verifier');
  const state = sessionStorage.getItem('oidc_state');
  sessionStorage.removeItem('oidc_verifier'); sessionStorage.removeItem('oidc_state');
  history.replaceState(null, '', location.pathname);
  if (!verifier || !state || state !== params.get('state')) throw new Error('OIDC state mismatch');
  const response = await fetch(`${config.issuer}/protocol/openid-connect/token`, {
    method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ grant_type: 'authorization_code', client_id: config.client_id,
      redirect_uri: `${location.origin}/`, code: params.get('code')!, code_verifier: verifier }),
  });
  if (!response.ok) throw new Error('OIDC token exchange failed');
  const result = await response.json() as { access_token: string };
  return result.access_token; // In-memory only. Reauthenticate after reload or expiry.
}
