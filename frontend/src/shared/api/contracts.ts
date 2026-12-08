/** Client-side checks mirror backend InputModel; the server remains authoritative. */
export type TenantCreate = {
  slug: string; plan_code: string; plan_version: number;
  site_name: string; manager_subject: string;
};
export type MemberGrant = { subject: string; role: 'operator'|'viewer'|'billing'; site_ids: string[] };

export function validateTenant(input: TenantCreate): TenantCreate {
  if (!/^[a-z0-9][a-z0-9-]{2,62}$/.test(input.slug)) throw new Error('Slug must have 3–63 lower-case letters, numbers or hyphens.');
  if (!input.site_name.trim() || input.site_name.length > 100 || !input.manager_subject.trim())
    throw new Error('Enter a site name and existing OIDC Manager subject.');
  if (!Number.isInteger(input.plan_version) || input.plan_version < 1) throw new Error('Invalid plan version.');
  return input;
}
export function validateMember(input: MemberGrant, ownSites: string[]): MemberGrant {
  if (!input.subject.trim() || input.subject.length > 200) throw new Error('Enter an existing OIDC subject.');
  if (!input.site_ids.length || new Set(input.site_ids).size !== input.site_ids.length ||
      input.site_ids.some(id=>!ownSites.includes(id))) throw new Error('Select one or more assigned sites.');
  return input;
}
