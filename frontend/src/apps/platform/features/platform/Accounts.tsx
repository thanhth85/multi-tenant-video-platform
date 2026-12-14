import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { api } from '../../api';
import { Notice } from '../../../../shared/ui/Notice';

type Account = { subject: string; username: string | null; email: string | null; role: number; status: number };
type TenantName = { id: string; slug: string };
type Manager = Account & { tenant_id: string; slug: string; console_url: string; status: number };
type Operator = { subject: string; username?: string; tenants?: { id: string; slug: string }[] };
type Issued = { username: string; password: string | null; emailed?: boolean; sign_in_updated?: boolean };

const STATUS: Record<number, string> = { 1: 'Active', 2: 'Inactive', 3: 'Blocked', [-1]: 'Deleted' };

function consoleUrl(base: string, slug: string) {
  return base.includes('{slug}') ? base.replaceAll('{slug}', slug) : `${base.replace(/\/$/, '')}/t/${slug}`;
}

function Roster({ columns, rows }: { columns: string[]; rows: ReactNode[][] }) {
  return <>
    <div className="table-scroll roster-table"><table><thead><tr>{columns.map(column => <th key={column}>{column}</th>)}</tr></thead>
      <tbody>{rows.map((cells, index) => <tr key={index}>{cells.map((cell, cellIndex) =>
        cellIndex === 0 ? <th key={cellIndex} scope="row">{cell}</th> : <td key={cellIndex}>{cell}</td>)}</tr>)}</tbody></table></div>
    <div className="roster-cards">{rows.map((cells, index) => <article className="roster-card" key={index}>
      {columns.map((column, cellIndex) => <p key={column}><strong>{column}</strong><span>{cells[cellIndex]}</span></p>)}</article>)}</div>
  </>;
}

export function Accounts({ token, role, subject }: { token: string; role?: 'manager' | 'operator' | null; subject: string }) {
  const manager = role === 'manager';
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [operators, setOperators] = useState<Operator[]>([]);
  const [managers, setManagers] = useState<Manager[]>([]);
  const [tenants, setTenants] = useState<TenantName[]>([]);
  const [allowlist, setAllowlist] = useState<{ cidr: string; note: string }[]>([]);
  const [base, setBase] = useState('http://127.0.0.1:5173');
  const [issued, setIssued] = useState<Issued | null>(null);
  const [message, setMessage] = useState('');
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let active = true;
    const loads: Promise<void>[] = [
      api<{ managers: Manager[]; base: string }>('/api/v1/platform/tenant-managers', token)
        .then(page => { if (active) { setManagers(page.managers); setBase(page.base); } }),
      api<{ logins: unknown[]; tenants: TenantName[] }>('/api/v1/platform/directory', token)
        .then(page => { if (active) setTenants(page.tenants); }),
    ];
    if (manager) {
      loads.push(api<{ accounts: Account[] }>('/api/v1/platform/accounts?role=manager', token)
        .then(page => api<{ accounts: Account[] }>('/api/v1/platform/accounts?role=operator', token)
          .then(operatorsPage => { if (active) setAccounts([...page.accounts, ...operatorsPage.accounts]); })));
      loads.push(api<{ operators: Operator[] }>('/api/v1/platform/operators', token)
        .then(page => { if (active) setOperators(page.operators); }));
      loads.push(api<{ allowlist: { cidr: string; note: string }[] }>('/api/v1/platform/allowlist', token)
        .then(page => { if (active) setAllowlist(page.allowlist); }));
    }
    void Promise.all(loads).catch(error => { if (active) setMessage((error as Error).message); });
    return () => { active = false; };
  }, [token, manager, revision]);

  function saved(result: Issued, form?: HTMLFormElement) {
    form?.reset();
    setIssued(result.password ? result : null);
    setMessage(result.password
      ? `Account ${result.username} is ready. Copy the password now; it is not stored and will not be shown again.`
      : result.emailed ? `Password for ${result.username} was emailed.`
      : result.sign_in_updated === false ? 'Status saved. The sign-in record could not be updated.' : 'Saved.');
    setRevision(value => value + 1);
  }
  async function submit(event: FormEvent<HTMLFormElement>, run: (data: FormData) => Promise<Issued>) {
    event.preventDefault();
    const form = event.currentTarget;
    try { saved(await run(new FormData(form)), form); }
    catch (error) { setMessage((error as Error).message); }
  }
  async function setStatus(path: string, status: number) {
    try {
      const result = await api<Issued>(path, token, 'POST', { status });
      saved({ username: '', password: null, sign_in_updated: result.sign_in_updated });
    } catch (error) { setMessage((error as Error).message); }
  }
  function actions(path: string, status: number, allowDelete: boolean) {
    const choices: [number, string][] = [[1, 'Activate'], [2, 'Deactivate'], [3, 'Block']];
    if (allowDelete) choices.push([-1, 'Delete']);
    return <span className="action-row">{choices.filter(([value]) => value !== status).map(([value, label]) =>
      <button type="button" className="quiet-button" key={value} onClick={() => void setStatus(path, value)}>{label}</button>)}</span>;
  }
  const people = (roleCode: number) => accounts.filter(account => account.role === roleCode);

  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">PLATFORM CONSOLE</span>
    <h1>Accounts</h1><p>Usernames and email addresses are stored here. Passwords stay with the identity provider.</p></div></div>
    <Notice message={message} onDismiss={() => setMessage('')} />
    {issued?.password && <div className="credential"><strong>One-time password for {issued.username}</strong>
      <p><code>{issued.password}</code></p><p className="small-note">This is the only time this password is shown.</p></div>}

    {manager && <section className="panel"><div className="panel-heading"><h2>Platform managers</h2></div>
      <form className="form-row" onSubmit={event => void submit(event, data => api('/api/v1/platform/accounts?role=manager', token, 'POST', {
        username: String(data.get('username') || '').trim(), email: String(data.get('email') || '').trim() }))}>
        <label>Username <input name="username" required minLength={2} maxLength={63} placeholder="thanh" pattern="[a-z][a-z0-9._-]{1,62}" autoComplete="off" /></label>
        <label>Email <input name="email" type="email" required maxLength={200} placeholder="thanh1910@gmail.com" /></label>
        <button>Create manager</button></form>
      <p className="small-note">Creating or changing a platform manager is allowed only from an approved network. Examples: thanh, platform-operator.</p>
      {people(1).length ? <Roster columns={['Username', 'Email', 'Status', 'Actions']} rows={people(1).map(account => [
        account.username || 'unknown login', account.email || '—', STATUS[account.status] || String(account.status),
        account.subject === subject ? 'This is you' : actions(`/api/v1/platform/accounts/${encodeURIComponent(account.subject)}/status`, account.status, true),
      ])} /> : <p className="muted">No platform managers.</p>}</section>}

    {manager && <section className="panel"><div className="panel-heading"><h2>Approved networks</h2></div>
      <form className="form-row" onSubmit={event => void submit(event, async data => {
        await api('/api/v1/platform/allowlist', token, 'POST', { cidr: String(data.get('cidr') || '').trim(), note: String(data.get('note') || '').trim() });
        return { username: 'network', password: null };
      })}>
        <label>Network <input name="cidr" required placeholder="203.0.113.0/24" autoComplete="off" /></label>
        <label>Note <input name="note" maxLength={200} placeholder="Office" /></label>
        <button>Add network</button></form>
      {allowlist.length ? <Roster columns={['Network', 'Note', 'Actions']} rows={allowlist.map(item => [item.cidr, item.note || '—',
        <button type="button" className="quiet-button" key={item.cidr} onClick={() => void api(`/api/v1/platform/allowlist/${item.cidr.split('/').map(encodeURIComponent).join('/')}`, token, 'DELETE')
          .then(() => saved({ username: 'network', password: null })).catch(error => setMessage((error as Error).message))}>Remove</button>])} />
        : <p className="muted">No approved network. New platform managers cannot be created until one is added.</p>}</section>}

    {manager && <section className="panel"><div className="panel-heading"><h2>Platform operators</h2></div>
      <form className="form-row" onSubmit={event => void submit(event, data => api('/api/v1/platform/accounts?role=operator', token, 'POST', {
        username: String(data.get('username') || '').trim(), email: String(data.get('email') || '').trim() }))}>
        <label>Username <input name="username" required minLength={2} maxLength={63} placeholder="platform-operator" pattern="[a-z][a-z0-9._-]{1,62}" autoComplete="off" /></label>
        <label>Email <input name="email" type="email" required maxLength={200} placeholder="ops@example.com" /></label>
        <button>Create operator</button></form>
      <form className="form-row" onSubmit={event => void submit(event, async data => {
        const username = String(data.get('username') || '').trim();
        const slug = String(data.get('slug') || '').trim();
        const operator = people(2).find(item => item.username === username);
        const tenant = tenants.find(item => item.slug === slug);
        if (!operator || !tenant) throw new Error('Choose an operator username and a tenant slug.');
        await api(`/api/v1/platform/operators/${encodeURIComponent(operator.subject)}/tenants/${tenant.id}`, token, 'PUT');
        return { username: operator.username || username, password: null };
      })}>
        <label>Operator <input name="username" required placeholder="platform-operator" list="operator-names" autoComplete="off" /></label>
        <label>Tenant slug <input name="slug" required placeholder="demo-a" list="tenant-slugs" autoComplete="off" /></label>
        <button>Assign tenant</button></form>
      <datalist id="operator-names">{people(2).map(item => <option key={item.subject} value={item.username || ''} />)}</datalist>
      <datalist id="tenant-slugs">{tenants.map(item => <option key={item.id} value={item.slug} />)}</datalist>
      {people(2).length ? <Roster columns={['Username', 'Email', 'Tenants', 'Status', 'Actions']} rows={people(2).map(account => {
        const assigned = operators.find(item => item.subject === account.subject);
        return [account.username || 'unknown login', account.email || '—',
          assigned?.tenants?.map(tenant => tenant.slug).join(', ') || '—', STATUS[account.status] || String(account.status),
          actions(`/api/v1/platform/accounts/${encodeURIComponent(account.subject)}/status`, account.status, true)];
      })} /> : <p className="muted">No platform operators.</p>}</section>}

    <section className="panel"><div className="panel-heading"><h2>Tenant managers</h2><span>{managers.length}</span></div>
      {manager && <form className="form-row" onSubmit={event => void submit(event, async data => {
        const slug = String(data.get('slug') || '').trim();
        const tenant = tenants.find(item => item.slug === slug);
        if (!tenant) throw new Error(`No tenant named "${slug}".`);
        return api('/api/v1/platform/tenant-managers', token, 'POST', {
          tenant_id: tenant.id, username: String(data.get('username') || '').trim(),
          email: String(data.get('email') || '').trim() });
      })}>
        <label>Tenant slug <input name="slug" required placeholder="hanoi-warehouse" list="tenant-slugs" autoComplete="off" /></label>
        <label>Username <input name="username" required minLength={2} maxLength={63} placeholder="site-manager" pattern="[a-z][a-z0-9._-]{1,62}" autoComplete="off" /></label>
        <label>Email <input name="email" type="email" required maxLength={200} placeholder="site@example.com" /></label>
        <button>Create tenant manager</button></form>}
      {manager && <form className="form-row" onSubmit={event => void submit(event, data => {
        const value = String(data.get('base') || '').trim();
        return api<{ base: string }>('/api/v1/platform/console-base', token, 'PUT', { base: value }).then(savedBase => {
          setBase(savedBase.base || value);
          return { username: 'console', password: null };
        });
      })}>
        <label>Tenant console address <input name="base" required minLength={8} maxLength={300} defaultValue={base} key={base}
          placeholder="https://{slug}.example.com" /></label>
        <button>Save address</button></form>}
      <p className="small-note">Put {'{slug}'} where the tenant name belongs, for example https://{'{slug}'}.example.com. Without it, the name is added as /t/slug. Preview: {consoleUrl(base, 'demo-a')}</p>
      {managers.length ? <Roster columns={['Username', 'Tenant', 'Console', 'Status', 'Actions']} rows={managers.map(item => [
        item.username || 'unknown login', item.slug, <a key={item.subject} href={item.console_url}>{item.console_url}</a>,
        STATUS[item.status] || String(item.status),
        actions(`/api/v1/platform/tenant-managers/${encodeURIComponent(item.subject)}/status`, item.status, manager),
      ])} /> : <p className="muted">No tenant managers in your scope.</p>}</section>

    {manager && <section className="panel"><div className="panel-heading"><h2>Provision a tenant</h2></div>
      <form className="form-row" onSubmit={event => void submit(event, data => api('/api/v1/platform/tenants/provision', token, 'POST', {
        slug: String(data.get('slug') || '').trim(), plan_code: String(data.get('plan_code') || 'standard').trim(),
        plan_version: Number(data.get('plan_version') || 1), site_name: String(data.get('site_name') || '').trim(),
        username: String(data.get('username') || '').trim(), email: String(data.get('email') || '').trim() }))}>
        <label>Slug <input name="slug" required minLength={3} maxLength={63} placeholder="hanoi-warehouse" pattern="[a-z0-9][a-z0-9-]{2,62}" autoComplete="off" /></label>
        <label>Site name <input name="site_name" required maxLength={100} placeholder="Kho Ha Noi" /></label>
        <label>Plan <input name="plan_code" required defaultValue="standard" maxLength={60} /></label>
        <label>Plan version <input name="plan_version" type="number" min={1} defaultValue={1} /></label>
        <label>Manager username <input name="username" required minLength={2} maxLength={63} placeholder="site-manager" pattern="[a-z][a-z0-9._-]{1,62}" autoComplete="off" /></label>
        <label>Manager email <input name="email" type="email" required maxLength={200} placeholder="site@example.com" /></label>
        <button>Provision tenant</button></form></section>}
  </div>;
}
