import { useEffect, useState } from 'react';
import { listReconciliationFindings, type ReconciliationFinding } from '../../api';
import type { Session } from '../../../../shared/types';

export function Reconciliation({ session }: { session: Session }) {
  const [rows, setRows] = useState<ReconciliationFinding[]>([]);
  useEffect(() => {
    if (session.role !== 'manager') return;
    let active = true;
    void listReconciliationFindings(session.token, session.tenantId)
      .then(result => { if (active) setRows(result.findings); })
      .catch(error => { if (active) session.notify((error as Error).message); });
    return () => { active = false; };
  }, [session.tenantId, session.token, session.role, session.revision, session.notify]);
  if (session.role !== 'manager') return null;
  return <div className="page-flow"><div className="page-heading"><div>
    <span className="eyebrow">TENANT CONSOLE</span><h1>Reconciliation</h1>
    <p>Drift between usage events, balances, and ready recording bytes. The worker writes these rows in TenantDB.</p>
  </div></div>
    <section className="panel">{rows.length ? <div className="table-scroll"><table><thead><tr>
      <th>Day</th><th>Kind</th><th>Expected bytes</th><th>Actual bytes</th><th>Detail</th>
    </tr></thead><tbody>
      {rows.map(row => <tr key={row.id}><th scope="row">{row.found_on}</th><td>{row.kind}</td>
        <td>{row.expected_bytes}</td><td>{row.actual_bytes}</td><td>{row.detail}</td></tr>)}
    </tbody></table></div> : <p className="muted">No findings for this tenant.</p>}</section></div>;
}