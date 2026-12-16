import { useEffect, useState } from "react";
import { financeApi } from "../../api";
import { errorMessage } from "../../api/client";
import { Alert } from "../../components/ui";
import { formatDate, formatMoney } from "../../utils/format";
import { StatusBadge } from "./FinancePage";

/** Worker view: only their own labour payments, kept very simple. */
export default function MyPaymentsPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { financeApi.myPayments().then(setData).catch((e) => setError(errorMessage(e))); }, []);
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="muted">Loading…</p>;
  return (
    <div className="my-payments">
      <h1>My payments</h1>
      <div className="stats stats-money">
        <div className="stat card"><div className="stat-value ok-text">{formatMoney(data.approved_total)}</div><div className="stat-label">Approved</div></div>
        <div className="stat card"><div className="stat-value">{formatMoney(data.pending_total)}</div><div className="stat-label">Waiting for approval</div></div>
      </div>
      {data.items.length === 0 ? <p className="muted big-text">No payments recorded for you yet.</p> : (
        <ul className="payment-list">
          {data.items.map((p) => (
            <li key={p.id} className="card">
              <div className="payment-amount">{formatMoney(p.amount)}</div>
              <div>{formatDate(p.date)} · {p.project.name}</div>
              <div className="muted">{p.days} days × {formatMoney(p.rate)} · {p.payment_mode_label}</div>
              <StatusBadge value={p.status} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
