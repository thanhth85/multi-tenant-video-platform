import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../../api';
import { validateMember, type MemberGrant } from '../../../../shared/api/contracts';
import type { Session } from '../../../../shared/types';

type Member={subject:string;username?:string;role:'manager'|'operator'|'viewer'|'billing';site_ids:string[]};
type Login={username:string;subject:string};
type Site={id:string;name:string};
export function Members({session}:{session:Session}) {
  const [members,setMembers]=useState<Member[]>([]);
  const [sites,setSites]=useState<Site[]>([]);
  const [logins,setLogins]=useState<Login[]>([]);
  useEffect(()=>{if(session.role!=='manager')return;let active=true;
    const base='/api/v1/tenants/'+session.tenantId;
    void Promise.all([
      api<{members:Member[]}>(base+'/members',session.token),
      api<{sites:Site[]}>(base+'/sites',session.token),
      api<{logins:Login[]}>(base+'/logins',session.token)])
      .then(([people,locations,directory])=>{if(active){setMembers(people.members);setSites(locations.sites);setLogins(directory.logins);}})
      .catch(e=>{if(active)session.notify((e as Error).message);});
    return()=>{active=false;};},[session.tenantId,session.token,session.role,session.revision]);
  if(session.role!=='manager')return null;
  async function add(e:FormEvent<HTMLFormElement>) {e.preventDefault();const form=e.currentTarget;
    const data=new FormData(form);
    const username=String(data.get('username')||'').trim();
    const login=logins.find(item=>item.username===username);
    if(!login){session.notify(`No login named "${username}". A Platform Manager creates the login first.`);return;}
    try{const payload=validateMember({
      subject:login.subject,
      role:String(data.get('role')) as MemberGrant['role'],
      site_ids:data.getAll('site_ids').map(String)
    },sites.map(s=>s.id));
      await api('/api/v1/tenants/'+session.tenantId+'/members',session.token,'PUT',payload);
      form.reset();session.refresh();}catch(err){session.notify((err as Error).message);}}
  async function remove(subject:string){
    try{await api('/api/v1/tenants/'+session.tenantId+'/members/'+encodeURIComponent(subject),session.token,'DELETE');
      session.refresh();}catch(err){session.notify((err as Error).message);}}
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Members</h1><p>Delegate only sites assigned to you. A Platform Manager creates the login first.</p></div></div>
    <datalist id="tenant-logins">{logins.map(item=><option key={item.subject} value={item.username}/>)}</datalist>
    <section className="panel"><div className="panel-heading"><h2>Add or update member</h2></div>
      <form onSubmit={add} className="form-row"><label>Username <input name="username" list="tenant-logins" required maxLength={200} placeholder="operator" autoComplete="off"/></label>
        <label>Role <select name="role"><option>operator</option><option>viewer</option><option>billing</option></select></label>
        <label>Site scope <select name="site_ids" multiple required size={Math.min(Math.max(sites.length,2),5)}>
          {sites.map(site=><option key={site.id} value={site.id}>{site.name}</option>)}</select>
        </label><button>Save member</button></form>
      <p className="small-note">Use the sign-in name, for example operator, viewer or billing. Site names are shown instead of ids.</p></section>
    <section className="panel"><div className="panel-heading"><h2>Visible members</h2><span>{members.length} member(s)</span></div>
      {members.length?<div className="table-scroll"><table><thead><tr><th>Username</th><th>Role</th><th>Sites</th><th>Action</th></tr></thead><tbody>
        {members.map(m=><tr key={m.subject}><th scope="row">{m.username||'unknown login'}</th>
          <td>{m.role}</td><td>{m.site_ids.map(id=>sites.find(s=>s.id===id)?.name||id).join(', ')}</td>
          <td>{m.role!=='manager'&&<button className="quiet-button" onClick={()=>void remove(m.subject)}>Remove</button>}</td>
        </tr>)}</tbody></table></div>
        :<p className="muted">No members in your sites.</p>}</section></div>;
}
