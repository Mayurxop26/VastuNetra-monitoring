/** Placeholder for the Phase 2 modules. Deliberately shows no numbers or sample charts. */
const PLANNED = {
  finance: {
    title: "Finance",
    module: "Module 7",
    items: ["Budget per project and per stage", "Expenses with bills/receipts", "Payments to contractors and workers",
            "Budget vs actual spend, linked to verified progress"],
  },
  reports: {
    title: "Reports",
    module: "Module 8",
    items: ["Project progress report (verified vs AI-estimated)", "Photo authenticity summary",
            "Delay report", "Export as PDF / Excel"],
  },
};

export default function ComingSoonPage({ which }) {
  const p = PLANNED[which];
  return (
    <div className="card coming-soon">
      <h1>{p.title} <span className="badge badge-phase2">Coming in Phase 2</span></h1>
      <p>This is {p.module}. It is planned for the next phase of the project and is not built yet.</p>
      <h2>Planned features</h2>
      <ul>{p.items.map((i) => <li key={i}>{i}</li>)}</ul>
    </div>
  );
}
