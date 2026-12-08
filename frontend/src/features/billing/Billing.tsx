import { useEffect, useState, type FormEvent } from 'react';
import { api } from '../../shared/api/client';
import type { Session } from '../../shared/types';
type Invoice={id:string;month:string;amount_usd:string};
export function Billing({session}:{session:Session}) {
  const [month,setMonth]=useState(new Date().toISOString().slice(0,7));
  const [preview,setPreview]=useState('');const [invoices,setInvoices]=useState<Invoice[]>([]);
  useEffect(()=>{if(session.role!=='manager'&&session.role!=='billing')return;
    let active=true;void api<{invoices:Invoice[]}>(`/api/tenants/${session.tenantId}/invoices`,session.token)
      .then(x=>{if(active)setInvoices(x.invoices);}).catch(e=>session.notify(e.message));return()=>{active=false;};},
    [session.tenantId,session.token,session.role,session.revision]);
  if(session.role!=='manager'&&session.role!=='billing')return null;
  async function replay(e:FormEvent){e.preventDefault();try{const x=await api<object>(
    `/api/tenants/${session.tenantId}/invoice-preview?month=${month}`,session.token);setPreview(JSON.stringify(x,null,2));}
    catch(err){session.notify((err as Error).message);}}
  async function close(){try{await api(`/api/tenants/${session.tenantId}/invoices/${month}/close`,session.token,'POST');
    session.refresh();}catch(err){session.notify((err as Error).message);}}
  return <div className="page-flow"><div className="page-heading"><div><span className="eyebrow">TENANT CONSOLE</span>
    <h1>Invoices</h1><p>Replay the ledger for a UTC month and close a finished month.</p></div></div>
    <section className="panel"><div className="panel-heading"><h2>Invoice preview</h2><span>UTC calendar</span></div>
      <form className="form-row" onSubmit={replay}><label>Month <input type="month" value={month}
        onChange={e=>setMonth(e.target.value)}/></label><button>Preview</button>
        <button className="quiet-button" type="button" onClick={()=>void close()}>Close completed month</button></form>
      {preview&&<pre>{preview}</pre>}<p className="small-note">Invoice close is a pilot snapshot; late events and tax/proration require production rules.</p></section>
    <section className="panel"><div className="panel-heading"><h2>Closed invoices</h2><span>{invoices.length} in this list</span></div>
      {invoices.length?<div className="table-scroll"><table><thead><tr><th>UTC month</th><th>Amount</th><th>Invoice ID</th></tr></thead><tbody>
        {invoices.map(i=><tr key={i.id}><th scope="row">{i.month}</th><td>USD {i.amount_usd}</td><td><code>{i.id}</code></td></tr>)}</tbody></table></div>
        :<p className="muted">No closed invoices yet.</p>}</section></div>;
}
