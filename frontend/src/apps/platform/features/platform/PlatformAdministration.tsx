import { useEffect, useState, type FormEvent } from 'react';
import { api, createPlatformIdentity } from '../../api';
import { validateTenant, type TenantCreate } from '../../../../shared/api/contracts';

type Operator={subject:string;tenant_ids:string[]};
export function PlatformAdministration({token,role}:{token:string;role?:'manager'|'operator'|null}) {
  const [operators,setOperators]=useState<Operator[]>([]);
  const [message,setMessage]=useState('');
  const [revision,setRevision]=useState(0);
  const [pending,setPending]=useState<string>('');
  useEffect(()=>{if(role!=='manager')return;let active=true;
    void api<{operators:Operator[]}>('/api/v1/platform/operators',token)
      .then(x=>{if(active)setOperators(x.operators);}).catch(e=>{if(active)setMessage((e as Error).message);});
    return()=>{active=false;};},[role,token,revision]);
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
      f.reset();setMessage(`Login created. Subject ${created.subject}. Use it when assigning a role.`);}
    catch(err){setMessage((err as Error).message);}}
  function operator(e:FormEvent<HTMLFormElement>) {e.preventDefault();const f=e.currentTarget;
    const subject=String(new FormData(f).get('subject')||'').trim();
    void run(()=>api('/api/v1/platform/operators',token,'POST',{subject}),f);}
  function assign(e:FormEvent<HTMLFormElement>) {e.preventDefault();const f=e.currentTarget;
    const data=new FormData(f);const subject=String(data.get('subject')||'');
    const tenant=String(data.get('tenant_id')||'');
    void run(()=>api('/api/v1/platform/operators/'+encodeURIComponent(subject)+'/tenants/'+encodeURIComponent(tenant),token,'PUT'),f);}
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
      manager_subject:String(data.get('manager_subject')||'').trim()});
      void run(()=>api('/api/v1/platform/tenants',token,'POST',payload),f);
    }catch(err){setMessage((err as Error).message);}}
  function siteManager(e:FormEvent<HTMLFormElement>) {e.preventDefault();const f=e.currentTarget;
    const data=new FormData(f);
    const tenantId=String(data.get('tenant_id')||'');
    void run(()=>api('/api/v1/platform/tenants/'+encodeURIComponent(tenantId)+'/site-managers',token,'POST',{
      site_name:String(data.get('site_name')||'').trim(),
      manager_subject:String(data.get('manager_subject')||'').trim()}),f);}
  return <div className="page-flow"><div className="page-heading"><div>
    <span className="eyebrow">PLATFORM CONSOLE</span><h1>Administration</h1>
    <p>Assign operators to tenants; provision a site Manager using an existing OIDC identity.</p>
  </div></div>{message&&<p role="status" className="notice">{message}</p>}
    {role==='manager'&&<section className="panel"><h2>Create an OIDC login</h2>
      <form onSubmit={event=>void identity(event)} className="form-row">
        <label>Username <input name="username" required maxLength={200}/></label>
        <label>Email <input name="email" type="email" maxLength={200}/></label>
        <label>Temporary password <input name="temporary_password" type="password" required minLength={12} maxLength={200}/></label>
        <button>Create login</button></form>
      <p className="small-note">The password is sent to the identity provider and is not stored in either database. Stage and product read the admin credentials from the server environment file.</p>
    </section>}
    {role==='manager'&&<section className="panel"><h2>Platform Operators</h2>
      <form onSubmit={operator} className="form-row"><label>Existing OIDC subject
        <input name="subject" required maxLength={200}/></label><button>Create Operator</button></form>
      <form onSubmit={assign} className="form-row"><label>Operator subject
        <input name="subject" required maxLength={200}/></label><label>Tenant ID
        <input name="tenant_id" required/></label><button>Grant tenant</button></form>
      <div className="table-scroll"><table><thead><tr><th>Operator subject</th><th>Assigned tenants</th></tr></thead>
        <tbody>{operators.map(item=><tr key={item.subject}><td><code>{item.subject}</code></td>
          <td>{item.tenant_ids.length ? item.tenant_ids.map(id=><div key={id}><code>{id}</code>
            <button className="quiet-button" type="button" onClick={()=>void revoke(item.subject,id)}>Revoke</button>
          </div>):'None'}</td></tr>)}</tbody></table></div>
    </section>}
    <section className="panel"><h2>Create tenant and first site Manager</h2>
      <form onSubmit={tenant} className="form-row">
        <label>Slug <input name="slug" required minLength={3} maxLength={63}/></label>
        <label>Plan <select name="plan_code"><option>standard</option><option>business</option><option>enterprise</option></select></label>
        <label>Version <input name="plan_version" type="number" min={1} defaultValue={1}/></label>
        <label>First site <input name="site_name" required maxLength={100}/></label>
        <label>Manager OIDC subject <input name="manager_subject" required maxLength={200}/></label>
        <button>Create tenant</button></form></section>
    <section className="panel"><h2>Add a site Manager to an assigned tenant</h2>
      <form onSubmit={siteManager} className="form-row">
        <label>Tenant ID <input name="tenant_id" required/></label>
        <label>New site <input name="site_name" required maxLength={100}/></label>
        <label>Manager OIDC subject <input name="manager_subject" required maxLength={200}/></label>
        <button>Create site & Manager</button></form></section>
  </div>;
}
