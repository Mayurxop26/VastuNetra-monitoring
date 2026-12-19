import { formatDateTime } from "../utils/format";
import { useEffect, useState } from "react";
import { authenticityApi } from "../api";
import { errorMessage } from "../api/client";
import { Alert, Pagination } from "./ui";

const ACTION_LABELS = {
  "authenticity.report_created": "Authenticity check completed",
  "authenticity.check_requested": "Authenticity re-check requested",
  "authenticity.review_approved": "Photo approved in authenticity review",
  "authenticity.review_rejected": "Photo rejected in authenticity review",
  "image.approved": "Photo approved",
  "image.flagged": "Photo flagged",
  "image.pending_analysis": "Photo status reset",
  "image.analysed": "Photo status set to analysed",
};

function describe(entry) {
  const d = entry.details || {};
  const parts = [];
  if (d.verdict) parts.push(`verdict: ${d.verdict.replace("_", " ")}`);
  if (d.score !== undefined) parts.push(`score ${Math.round(d.score * 100)}%`);
  if (d.note) parts.push(`note: “${d.note}”`);
  if (d.image_status_after && d.image_status_after !== d.image_status_before) parts.push(`photo → ${d.image_status_after}`);
  return parts.join(" · ");
}

/** Read-only project audit log (Admin / Project Manager). Entries can never be edited or deleted. */
export default function AuditLogPanel({ projectId }) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    authenticityApi.projectAuditLog(projectId, { page, per_page: 25 }).then(setData).catch((e) => setError(errorMessage(e)));
  }, [projectId, page]);

  return (
    <div className="card table-wrap">
      <Alert>{error}</Alert>
      {data && data.items.length === 0 && <p className="muted center">No entries yet.</p>}
      {data && data.items.length > 0 && (
        <table>
          <thead><tr><th>When</th><th>Who</th><th>What</th><th>Photo</th><th>Details</th></tr></thead>
          <tbody>
            {data.items.map((e) => (
              <tr key={e.id}>
                <td className="small">{formatDateTime(e.created_at)}</td>
                <td>{e.actor.name}</td>
                <td>{ACTION_LABELS[e.action] || e.action}</td>
                <td>{e.entity_type === "image" ? `#${e.entity_id}` : `${e.entity_type} #${e.entity_id}`}</td>
                <td className="small">{describe(e)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {data && <Pagination page={data.page} pages={data.pages} onChange={setPage} />}
    </div>
  );
}
