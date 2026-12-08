import type {Config,Identity, Tenant} from './client';

function object(value: unknown): value is Record<string,unknown> {
  return typeof value==='object' && value!==null && !Array.isArray(value);
}
export function parseConfig(value:unknown):Config {
  if (!object(value) || typeof value.issuer!=='string' || typeof value.client_id!=='string'
      || typeof value.audience!=='string') throw new Error('Invalid console configuration');
  return value as Config;
}
export function parseIdentity(value:unknown,area:'platform'|'tenant'):Identity {
  if (!object(value) || typeof value.subject!=='string' || !Array.isArray(value.tenants))
    throw new Error('Invalid identity response');
  if (area==='platform' && !['manager','operator'].includes(String(value.platform_role)))
    throw new Error('No Platform Console access');
  if (!value.tenants.every((item):item is Tenant=>
    object(item) && typeof item.tenant_id==='string' && typeof item.slug==='string'
      && ['manager','operator','viewer','billing'].includes(String(item.role))))
    throw new Error('Invalid tenant membership response');
  return value as Identity;
}
