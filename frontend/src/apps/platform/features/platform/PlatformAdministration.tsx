import { useEffect, useState, type FormEvent } from 'react';
import { api, createPlatformIdentity } from '../../api';
import { Notice } from '../../../../shared/ui/Notice';
import { validateTenant, type TenantCreate } from '../../../../shared/api/contracts';

type Login={username:string;subject:string};
type TenantName={id:string;slug:string};
type Operator={subject:string;username?:string;tenant_ids:string[];tenants?:{id:string;slug:string}[]};
export function PlatformAdministration({token,role}:{token:string;role?:'manager'|'operator'|null}) {
  const [operators,setOperators]=useState<Operator[]>([]);
  const [logins,setLogins]=useState<Login[]>([]);
  const [tenants,setTenants]=useState<TenantName[]>([]);
  const [message,setMessage]=useState('');
  const [revision,setRevision]=useState(0);
  const [pending,setPending]=useState<string>('');
  useEffect(()=>{if(role!=='manager')return;let active=true;
    void api<{operators:Operator[]}>('/api/v1/platform/operators',token)
      .then(x=>{if(active)setOperators(x.operators);}).catch(e=>{if(active)setMessage((e as Error).message);});
    return()=>{active=false;};},[role,token,revision]);
  useEffect(()=>{if(!token)return;let active=true;
    void api<{logins:Login[];tenants:TenantName[]}>('/api/v1/platform/directory',token)
      .then(page=>{if(active){setLogins(page.logins);setTenants(page.tenants);}})
      .catch(e=>{if(active)setMessage((e as Error).message);});
    return()=>{active=false;};},[token,revision]);
  useEffect(()=>{if(!pending)return;let active=true;
    const timer=window.setInterval(()=>{void api<{status:string;last_error:string|null}>(
      '/api/v1/platform/operations/'+encodeURIComponent(pending),token).then(result=>{
      if(!active)return;
      if(result.status==='active'){setMessage('Provisioning complete. Tenant access is active.');setPending('');}
      else if(result.status==='failed'){setMessage('Provisioning needs attention: '+(result.last_error||'Unknown error'));setPending('');}
    }).catch(e=>{if(active)setMessage((e as Error).message);});},3000);
    return()=>{active=false;window.clearInterval(timer);};},[pending,token]);
  async function run(request:()=>Promise<unknown>,form:HTMLFormElement){
    try{const result=await request() as {status?:string;operation_id?:string};form.reset();
      if(result?.status==='provisioning' && result.operation_id){setPending(result.operation_id);
        setMessage('Provisioning in progress. Operation '+result.operation_id);}
      else setMessage('Saved. Access is effective on the next request.');
      setRevision(n=>n+1);}catch(e){setMessage((e as Error).message);}
  }
  async function identity(e:FormEvent<HTMLFormElement>){e.preventDefault();const f=e.currentTarget;const data=new FormData(f);
    const email=String(data.get('email')||'').trim();
    try{const created=await createPlatformIdentity(token,{username:String(data.get('username')||'').trim(),
      email:email||null,temporary_password:String(data.get('temporary_password')||'')});
      f.reset();setRevision(n=>n+1);
      setMessage(`Login created for ${created.username}. Use that username when assigning a role.`);}
    catch(err){setMessage((err as Error).message);}}
  function loginSubject(username:string){
    const found=logins.find(item=>item.username===username);
    if(!found)throw new Error(`No login named "${username}". Create that OIDC login first.`);
    return found.subject;}
  function tenantBySlug(slug:string){
    const found=tenants.find(item=>item.slug===slug);
    if(!found)throw new Error(`No tenant named "${slug}".`);
    return found.id;}
  function operator(e:FormEvent<HTMLFormElement>) {e.preventDefault();const f=e.currentTarget;
    const username=String(new FormData(f).get('username')||'').trim();
    try{const subject=loginSubject(username);
      void run(()=>api('/api/v1/platform/operators',token,'POST',{subject}),f);}
    catch(err){setMessage((err as Error).message);}}
  function assign(e:FormEvent<HTMLFormElement>) {e.preventDefault();const f=e.currentTarget;
    const data=new FormData(f);
    try{const subject=loginSubject(String(data.get('username')||'').trim());
      const tenant=tenantBySlug(String(data.get('slug')||''));
      void run(()=>api('/api/v1/platform/operators/'+encodeURIComponent(subject)+'/tenants/'+encodeURIComponent(tenant),token,'PUT'),f);}
    catch(err){setMessage((err as Error).message);}}
  async function revoke(subject:string,tenant:string) {
    try{await api('/api/v1/platform/operators/'+encodeURIComponent(subject)+'/tenants/'+encodeURIComponent(tenant),
      token,'DELETE');setRevision(n=>n+1);setMessage('Tenant assignment revoked.');}
    catch(err){setMessage((err as Error).message);}
  }
  function tenant(e:FormEvent<HTMLFormElement>) {e.preventDefault();const f=e.currentTarget;
    const data=new FormData(f);
    try{const payload:TenantCreate=validateTenant({
      slug:String(data.get('slug')||'').trim(),plan_code:String(data.get('plan_code')||'standard'),
      plan_version:Number(data.get('plan_version')||1),site_name:String(data.get('site_name')||'').trim(),
      manager_subject:loginSubject(String(data.get('manager_username')||'').trim())});
      void run(()=>api('/api/v1/platform/tenants',token,'POST',payload),f);
    }catch(err){setMessage((err as Error).message);}}
  function siteManager(e:FormEvent<HTMLFormElement>) {e.preventDefault();const f=e.currentTarget;
    const data=new FormData(f);
    try{const tenantId=tenantBySlug(String(data.get('slug')||''));
      const manager=loginSubject(String(data.get('manager_username')||'').trim());
      void run(()=>api('/api/v1/platform/tenants/'+encodeURIComponent(tenantId)+'/site-managers',token,'POST',{
        site_name:String(data.get('site_name')||'').trim(), manager_subject:manager}),f);}
    catch(err){setMessage((err as Error).message);}}
  return <div className="page-flow"><div className="page-heading"><div>
    <span className="eyebrow">PLATFORM CONSOLE</span><h1>Administration</h1>
    <p>Assign operators to tenants; provision a site Manager using an existing login.</p>
  </div></div><Notice message={message} onDismiss={() => setMessage('')} />
    <datalist id="platform-logins">{logins.map(item=><option key={item.subject} value={item.username}/>)}</datalist>
    {role==='manager'&&<section className="panel"><h2>Create an OIDC login</h2>
      <form onSubmit={event=>void identity(event)} className="form-row">
        <label>Username <input name="username" required maxLength={200} placeholder="thanh" autoComplete="off"/></label>
        <label>Email <input name="email" type="email" maxLength={200} placeholder="thanh1910@gmail.com"/></label>
        <label>Temporary password <input name="temporary_password" type="password" required minLength={12} maxLength={200}/></label>
        <button>Create login</button></form>
      <p className="small-note">Username is the sign-in name, for example thanh or site-manager. The identity provider id is stored in the database and is not shown here. The password is temporary and is not stored in either database.</p>
    </section>}
    {role==='manager'&&<section className="panel"><h2>Platform Operators</h2>
      <form onSubmit={operator} className="form-row"><label>Username
        <input name="username" list="platform-logins" required maxLength={200} placeholder="platform-operator" autoComplete="off"/></label>
        <button>Create Operator</button></form>
      <form onSubmit={assign} className="form-row"><label>Username
        <input name="username" list="platform-logins" required maxLength={200} placeholder="platform-operator" autoComplete="off"/></label>
        <label>Tenant <select name="slug" required defaultValue="">
          <option value="" disabled>Choose a tenant</option>
          {tenants.map(item=><option key={item.id} value={item.slug}>{item.slug}</option>)}
        </select></label><button>Grant tenant</button></form>
      <div className="table-scroll"><table><thead><tr><th>Operator</th><th>Assigned tenants</th></tr></thead>
        <tbody>{operators.map(item=><tr key={item.subject}><td>{item.username||'unknown login'}</td>
          <td>{(item.tenants||[]).length ? (item.tenants||[]).map(tenant=><div key={tenant.id}>{tenant.slug}
            <button className="quiet-button" type="button" onClick={()=>void revoke(item.subject,tenant.id)}>Revoke</button>
          </div>):'None'}</td></tr>)}</tbody></table></div>
      <p className="small-note">Tenant names use the slug, for example demo-a or hanoi-warehouse. Letters, numbers and hyphens only, 3 to 63 characters.</p>
    </section>}
    <section className="panel"><h2>Create tenant and first site Manager</h2>
      <form onSubmit={tenant} className="form-row">
        <label>Tenant <input name="slug" required minLength={3} maxLength={63} placeholder="hanoi-warehouse" autoComplete="off"/></label>
        <label>Plan <select name="plan_code"><option>standard</option><option>business</option><option>enterprise</option></select></label>
        <label>Version <input name="plan_version" type="number" min={1} defaultValue={1}/></label>
        <label>First site <input name="site_name" required maxLength={100} placeholder="Kho Ha Noi"/></label>
        <label>Manager username <input name="manager_username" list="platform-logins" required maxLength={200} placeholder="site-manager" autoComplete="off"/></label>
        <button>Create tenant</button></form></section>
    <section className="panel"><h2>Add a site Manager to an assigned tenant</h2>
      <form onSubmit={siteManager} className="form-row">
        <label>Tenant <select name="slug" required defaultValue="">
          <option value="" disabled>Choose a tenant</option>
          {tenants.map(item=><option key={item.id} value={item.slug}>{item.slug}</option>)}
        </select></label>
        <label>New site <input name="site_name" required maxLength={100} placeholder="Cua hang 1"/></label>
        <label>Manager username <input name="manager_username" list="platform-logins" required maxLength={200} placeholder="site-manager" autoComplete="off"/></label>
        <button>Create site & Manager</button></form></section>
  </div>;
}
