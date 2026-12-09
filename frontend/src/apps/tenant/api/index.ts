import { request } from '../../../shared/api/client';
export type {Config,Tenant,Identity,Camera,Plan,Summary,Health,PlatformTenant,PlatformOverview,Policy,Usage} from '../../../shared/api/client';
export {
  listReconciliationFindings, recordInvoicePayment, revokeCameraRoute,
} from '../../../generated/tenant-client';
export type {
  PaymentInput, PaymentRecorded, ReconciliationFinding, ReconciliationList, RouteRevoked,
} from '../../../generated/tenant-client';
export function api<T>(path: string, token: string, method='GET', body?: unknown): Promise<T> {
  return request<T>('tenant',path,token,method,body);
}
