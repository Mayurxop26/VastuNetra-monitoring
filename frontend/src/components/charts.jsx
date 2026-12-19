/** Module 8 charts (Recharts). Each chart takes API data as-is and shows an empty state instead of fake data. */
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { formatMoney } from "../utils/format";

export const CHART_COLORS = {
  verified: "var(--ink)",
  reported: "var(--chart-reported)",
  ai: "var(--chalk)",
  notStarted: "var(--chart-empty)",
  inProgress: "var(--st-painting)",
  completed: "var(--st-rcc_structure)",
  budget: "var(--chart-budget)",
  spent: "var(--ink)",
  pending: "var(--st-painting)",
  danger: "var(--danger)",
};
const CATEGORY_COLORS = ["var(--ink)", "var(--st-brickwork)", "var(--st-flooring)", "var(--st-excavation)", "var(--st-rcc_structure)", "var(--st-foundation)"];
const VERDICT_COLORS = { authentic: "var(--ok)", suspicious: "var(--warn)", likely_manipulated: "var(--danger)", inconclusive: "var(--st-foundation)" };
const VERDICT_LABELS = { authentic: "Authentic", suspicious: "Suspicious", likely_manipulated: "Likely manipulated", inconclusive: "Inconclusive" };

const axis = { fontSize: 12, fill: "var(--muted)" };
const lakh = (v) => {
  const n = Number(v);
  if (Math.abs(n) >= 1e7) return `₹${(n / 1e7).toFixed(1)} Cr`;
  if (Math.abs(n) >= 1e5) return `₹${(n / 1e5).toFixed(1)} L`;
  if (Math.abs(n) >= 1e3) return `₹${Math.round(n / 1e3)}k`;
  return `₹${n}`;
};
const shortDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

export function ChartCard({ title, note, empty, children, height = 260 }) {
  return (
    <section className="card chart-card" aria-label={title}>
      <h3 className="card-title">{title}</h3>
      {empty ? <p className="muted chart-empty">{empty}</p> : (
        <div className="chart-box" style={{ height }}>
          <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
        </div>
      )}
      {note && <p className="muted small">{note}</p>}
    </section>
  );
}

export function ProgressOverTimeChart({ history }) {
  const data = history?.series ?? [];
  const note = [
    "Verified = stages signed off by a PM; Reported = stage status; AI = mean of areas with an AI estimate (with confidence, see project page).",
    history?.note,
  ].filter(Boolean).join(" ");
  return (
    <ChartCard title="Progress over time" note={note}
               empty={data.length === 0 ? (history?.empty_reason || "No progress recorded yet.") : null}>
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
        <CartesianGrid stroke="var(--rule)" />
        <XAxis dataKey="date" tickFormatter={shortDate} tick={axis} />
        <YAxis domain={[0, 100]} unit="%" tick={axis} />
        <Tooltip labelFormatter={shortDate} formatter={(v) => (v == null ? "no data" : `${v}%`)} />
        <Legend />
        <Line type="stepAfter" dataKey="verified_percent" name="Verified" stroke={CHART_COLORS.verified} strokeWidth={2} dot isAnimationActive={false} />
        <Line type="stepAfter" dataKey="reported_percent" name="Reported" stroke={CHART_COLORS.reported} strokeWidth={2} dot isAnimationActive={false} />
        <Line type="stepAfter" dataKey="ai_percent" name="AI estimate" stroke={CHART_COLORS.ai} strokeWidth={2} strokeDasharray="5 4" dot connectNulls={false} isAnimationActive={false} />
      </LineChart>
    </ChartCard>
  );
}

export function StageCompletionChart({ stages }) {
  const anyAreas = stages?.some((s) => s.areas > 0);
  return (
    <ChartCard title="Stage completion across areas" empty={anyAreas ? null : "No site areas yet."}
               note="Number of areas in each status, per construction stage.">
      <BarChart data={stages} margin={{ top: 8, right: 16, bottom: 0, left: -16 }}>
        <CartesianGrid stroke="var(--rule)" vertical={false} />
        <XAxis dataKey="label" tick={axis} interval={0} angle={-25} textAnchor="end" height={60} />
        <YAxis allowDecimals={false} tick={axis} />
        <Tooltip />
        <Legend />
        <Bar dataKey="verified" name="Verified" stackId="s" fill={CHART_COLORS.verified} isAnimationActive={false} />
        <Bar dataKey="completed" name="Completed" stackId="s" fill={CHART_COLORS.completed} isAnimationActive={false} />
        <Bar dataKey="in_progress" name="In progress" stackId="s" fill={CHART_COLORS.inProgress} isAnimationActive={false} />
        <Bar dataKey="not_started" name="Not started" stackId="s" fill={CHART_COLORS.notStarted} isAnimationActive={false} />
      </BarChart>
    </ChartCard>
  );
}

export function BudgetVsActualChart({ rows, title = "Budget vs actual", leaveOutUnlinked = false }) {
  const unlinked = leaveOutUnlinked ? (rows ?? []).find((r) => r.key === null) : null;
  const data = (rows ?? []).filter((r) => !(unlinked && r === unlinked))
    .filter((r) => Number(r.budget) > 0 || Number(r.spent) > 0 || Number(r.pending) > 0)
    .map((r) => ({ ...r, budget: Number(r.budget), spent: Number(r.spent), pending: Number(r.pending) }));
  const note = "Spent = approved expenses. Red bars are over budget or spent without a budget."
    + (unlinked ? ` Not shown: budget not linked to a stage (${formatMoney(unlinked.budget)}, spent ${formatMoney(unlinked.spent)}).` : "");
  return (
    <ChartCard title={title} empty={data.length === 0 ? "No budget or expenses yet." : null} note={note}>
      <BarChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 8 }}>
        <CartesianGrid stroke="var(--rule)" vertical={false} />
        <XAxis dataKey="label" tick={axis} interval={0} angle={-20} textAnchor="end" height={56} />
        <YAxis tickFormatter={lakh} tick={axis} />
        <Tooltip formatter={(v) => formatMoney(v)} />
        <Legend />
        <Bar dataKey="budget" name="Budget" fill={CHART_COLORS.budget} isAnimationActive={false} />
        <Bar dataKey="spent" name="Spent" fill={CHART_COLORS.spent} isAnimationActive={false}>
          {data.map((r) => <Cell key={r.key ?? "none"} fill={r.status === "over" || r.status === "no_budget" ? CHART_COLORS.danger : CHART_COLORS.spent} />)}
        </Bar>
        <Bar dataKey="pending" name="Pending" fill={CHART_COLORS.pending} isAnimationActive={false} />
      </BarChart>
    </ChartCard>
  );
}

export function ExpenseBreakdownChart({ byCategory, byMonth }) {
  const cats = (byCategory ?? []).map((c) => ({ ...c, spent: Number(c.spent) }));
  const months = (byMonth ?? []).map((m) => ({ ...m, spent: Number(m.spent) }));
  return (
    <div className="chart-pair">
      <ChartCard title="Spending by category" empty={cats.length === 0 ? "No approved expenses yet." : null}>
        <PieChart>
          <Pie data={cats} dataKey="spent" nameKey="label" innerRadius="55%" outerRadius="85%" isAnimationActive={false}>
            {cats.map((c, i) => <Cell key={c.key} fill={CATEGORY_COLORS[i % CATEGORY_COLORS.length]} />)}
          </Pie>
          <Tooltip formatter={(v) => formatMoney(v)} />
          <Legend />
        </PieChart>
      </ChartCard>
      <ChartCard title="Spending by month" empty={months.length === 0 ? "No approved expenses yet." : null}>
        <BarChart data={months} margin={{ top: 8, right: 16, bottom: 0, left: 8 }}>
          <CartesianGrid stroke="var(--rule)" vertical={false} />
          <XAxis dataKey="month" tick={axis} />
          <YAxis tickFormatter={lakh} tick={axis} />
          <Tooltip formatter={(v) => formatMoney(v)} />
          <Bar dataKey="spent" name="Approved spend" fill={CHART_COLORS.spent} isAnimationActive={false} />
        </BarChart>
      </ChartCard>
    </div>
  );
}

export function AuthenticityChart({ data }) {
  const rows = (data?.verdicts ?? []).map((v) => ({ ...v, label: VERDICT_LABELS[v.verdict] ?? v.verdict }));
  const note = data ? `${data.checked} of ${data.photos} photos checked · ${data.review.pending} waiting for review · `
    + `${data.rejected_photos} photo(s) rejected by a person.` : null;
  return (
    <ChartCard title="Photo authenticity results" note={note}
               empty={!data || data.checked === 0 ? "No photo has been checked yet (the AI worker runs the checks)." : null}>
      <BarChart data={rows} layout="vertical" margin={{ top: 8, right: 16, bottom: 0, left: 40 }}>
        <CartesianGrid stroke="var(--rule)" horizontal={false} />
        <XAxis type="number" allowDecimals={false} tick={axis} />
        <YAxis type="category" dataKey="label" tick={axis} width={110} />
        <Tooltip />
        <Bar dataKey="count" name="Photos" isAnimationActive={false}>
          {rows.map((r) => <Cell key={r.verdict} fill={VERDICT_COLORS[r.verdict]} />)}
        </Bar>
      </BarChart>
    </ChartCard>
  );
}

/** Admin dashboard: budget vs spent per project (only projects with a finance card). */
export function ProjectSpendChart({ projects }) {
  const data = (projects ?? []).filter((p) => p.finance).map((p) => ({
    key: p.id, label: p.name, budget: Number(p.finance.budget), spent: Number(p.finance.spent),
    pending: Number(p.finance.pending), status: p.finance.status,
  }));
  return <BudgetVsActualChart rows={data} title="Spend vs budget by project" />;
}
