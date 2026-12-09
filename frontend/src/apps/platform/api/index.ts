import { request } from '../../../shared/api/client';
export type {Config,Tenant,Identity,Camera,Plan,Summary,Health,PlatformTenant,PlatformOverview,Policy,Usage} from '../../../shared/api/client';
export {
  changePlatformSubscription, createPlatformIdentity, listPlatformPlans,
} from '../../../generated/platform-client';
export type {
  IdentityCreated, IdentityInput, PlanList, PlanRecord, SubscriptionAccepted, SubscriptionInput,
} from '../../../generated/platform-client';
export function api<T>(path: string, token: string, method='GET', body?: unknown): Promise<T> {
  return request<T>('platform',path,token,method,body);
}
