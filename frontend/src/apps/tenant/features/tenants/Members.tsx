import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { api } from '../../api';
import type { Session } from '../../../../shared/types';

type Member = { subject: string; username?: string; email?: string | null; role: 'manager' | 'operator' | 'viewer' | 'billing';
  status?: number; site_ids: string[] };
type Site = { id: string; name: string };
const STATUS: Record<number, string> = { 1: 'Active', 2: 'Inactive', 3: 'Blocked' };

function Roster({ columns, rows }: { columns: string[]; rows: ReactNode[][] }) {
  return <>
    <div className="table-scroll roster-table"><table><thead><tr>{columns.map(column => <th key={column}>{column}</th>)}</tr></thead>
      <tbody>{rows.map((cells, index) => <tr key={index}>{cells.map((cell, cellIndex) =>
        cellIndex === 0 ? <th key={cellIndex} scope="row">{cell}</th> : <td key={cellIndex}>{cell}</td>)}</tr>)}</tbody></table></div>
    <div className="roster-cards">{rows.map((cells, index) => <article className="roster-card" key={index}>
      {columns.map((column, cellIndex) => <p key={column}><strong>{column}</strong><span>{cells[cellIndex]}</span></p>)}</article>)}</div>
  </>;
}

export function Members({ session }: { session: Session }) {
  const [members, setMembers] = useState<Member[]>([]);
  const [sites, setSites] = useState<Site[]>([]);
  const [password, setPassword] = useState<{ username: string; password: string } | null>(null);
  useEffect(() => {
    if (session.role !== 'manager') return;
    let active = true;
    const base = '/api/v1/tenants/' + session.tenantId;
    void Promise.all([api<{ members: Member[] }>(base + '/members', session.token), api<{ sites: Site[] }>(base + '/sites', session.token)])
      .then(([people, locations]) => { if (active) { setMembers(people.members); setSites(locations.sites); } })
      .catch(error => { if (active) session.notify((error as Error).message); });
    return () => { active = false; };
  }, [session.tenantId, session.token, session.role, session.revision]);
  if (session.role !== 'manager') return null;
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const siteIds = data.getAll('site_ids').map(String);
    if (!siteIds.length) { session.notify('Tick at least one site this person can open.'); return; }
    try {
      const created = await api<{ username: string; password: string | null; emailed?: boolean }>(
        '/api/v1/tenants/' + session.tenantId + '/accounts', session.token, 'POST', {
          username: String(data.get('username') || '').trim(),
          email: String(data.get('email') || '').trim(),
          role: String(data.get('role')), site_ids: siteIds });
      form.reset();
      setPassword(created.password ? { username: created.username, password: created.password } : null);
      session.notify(created.password ? `Account ${created.username} is ready. Copy the password now.`
        : created.emailed ? `Password for ${created.username} was emailed.` : 'Saved.');
      session.refresh();
    } catch (error) { session.notify((error as Error).message); }
  }
  async function setStatus(subject: string, status: number) {
    try {
      await api('/api/v1/tenants/' + session.tenantId + '/accounts/' + encodeURIComponent(subject) + '/status',
        session.token, 'POST', { status });
      session.notify('Saved.');
      session.refresh();
    } catch (error) { session.notify((error as Error).message); }
  }
  const rows = members.map(member => {
    const mine = member.subject === session.subject;
    const choices: [number, string][] = [[1, 'Activate'], [2, 'Deactivate'], [3, 'Block'], [-1, 'Delete']];
    const actions = member.role === 'manager' ? 'Tenant manager' : <span className="action-row">
      {choices.filter(([value]) => value !== member.status).map(([value, label]) =>
        <button type="button" className="quiet-button" key={value}
          onClick={() => void setStatus(member.subject, value)}>{label}</button>)}
    </span>;
    return [member.username || 'unknown login', member.role,
      member.site_ids.map(id => sites.find(site => site.id === id)?.name || id).join(', ') || '—',
      STATUS[member.status || 1] || 'Active', mine ? 'This is you' : actions];
  });
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Members</h1><p>Create operators, viewers, and billing users for sites you manage. A tenant manager is created from the Platform Console.</p></div></div>
    {password && <div className="credential"><strong>One-time password for {password.username}</strong>
      <p><code>{password.password}</code></p><p className="small-note">This is the only time this password is shown.</p></div>}
    <section className="panel"><div className="panel-heading"><h2>New member</h2></div>
      <form onSubmit={event => void create(event)} className="form-row">
        <label>Username <input name="username" required minLength={2} maxLength={63} placeholder="billing-hanoi" pattern="[a-z][a-z0-9._-]{1,62}" autoComplete="off" /></label>
        <label>Email <input name="email" type="email" required maxLength={200} placeholder="billing@example.com" /></label>
        <label>Role <select name="role"><option>operator</option><option>viewer</option><option>billing</option></select></label>
        <fieldset className="site-choices"><legend>Sites this person can open</legend>
          {sites.length ? sites.map(site => <label className="check-row" key={site.id}>
            <input type="checkbox" name="site_ids" value={site.id} />{site.name}</label>)
            : <p className="muted">No sites are assigned to you yet.</p>}
        </fieldset>
        <button>Create member</button></form>
      <p className="small-note">Tick each place whose cameras this member should see. A password is generated once.</p></section>
    <section className="panel"><div className="panel-heading"><h2>People</h2><span>{members.length}</span></div>
      {members.length ? <Roster columns={['Username', 'Role', 'Sites', 'Status', 'Actions']} rows={rows} />
        : <p className="muted">No members yet.</p>}</section></div>;
}
