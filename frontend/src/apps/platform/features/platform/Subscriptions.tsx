import { useEffect, useState, type FormEvent } from 'react';
import { changePlatformSubscription, listPlatformPlans, type PlanRecord } from '../../api';
import { Notice } from '../../../../shared/ui/Notice';

export function Subscriptions({ token }: { token: string }) {
  const [plans, setPlans] = useState<PlanRecord[]>([]);
  const [message, setMessage] = useState('');
  useEffect(() => {
    let active = true;
    void listPlatformPlans(token).then(result => { if (active) setPlans(result.plans); })
      .catch(error => { if (active) setMessage((error as Error).message); });
    return () => { active = false; };
  }, [token]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      const result = await changePlatformSubscription(token, String(data.get('tenant_id') || ''), {
        plan_code: String(data.get('plan_code') || ''),
        plan_version: Number(data.get('plan_version') || 1),
      });
      form.reset();
      setMessage(`Subscription change accepted. Operation ${result.operation_id} is provisioning.`);
    } catch (error) {
      setMessage((error as Error).message);
    }
  }
  return <div className="page-flow"><div className="page-heading"><div>
    <span className="eyebrow">PLATFORM CONSOLE</span><h1>Subscriptions</h1>
    <p>A plan change is written in CommonDB and applied to TenantDB by the outbox.</p>
  </div></div>
    <Notice message={message} onDismiss={() => setMessage('')} />
    <section className="panel"><h2>Change an active tenant plan</h2>
      <form className="form-row" onSubmit={event => void submit(event)}>
        <label>Tenant ID <input name="tenant_id" required/></label>
        <label>Plan <select name="plan_code" required>
          {plans.length ? plans.map(plan =>
            <option key={`${plan.code}-${plan.version}`} value={plan.code}>{plan.code}</option>)
            : <option value="standard">standard</option>}
        </select></label>
        <label>Version <input name="plan_version" type="number" min={1} defaultValue={1} required/></label>
        <button>Change subscription</button>
      </form></section>
    <section className="panel"><h2>Plan catalog</h2>
      {plans.length ? <div className="table-scroll"><table><thead><tr>
        <th>Code</th><th>Version</th><th>Cameras</th><th>Retention days</th><th>Monthly USD</th>
      </tr></thead><tbody>
        {plans.map(plan => <tr key={`${plan.code}-${plan.version}`}><th scope="row">{plan.code}</th>
          <td>{plan.version}</td><td>{plan.camera_limit}</td><td>{plan.max_retention_days}</td>
          <td>{plan.monthly_usd}</td></tr>)}
      </tbody></table></div> : <p className="muted">No plans loaded.</p>}
    </section></div>;
}