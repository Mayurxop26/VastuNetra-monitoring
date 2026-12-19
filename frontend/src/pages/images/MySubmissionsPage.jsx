import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { workflowApi } from "../../api";
import { errorMessage } from "../../api/client";
import AuthImage from "../../components/AuthImage";
import { Alert, Pagination } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { ROLES } from "../../utils/roles";

const SIMPLE_STATUS = {
  approved: ["Approved", "sub-ok"],
  rejected: ["Rejected", "sub-bad"],
};

/** The user's own uploads and what happened to them. Big and simple for Workers. */
export default function MySubmissionsPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const highlight = Number(params.get("image")) || null;
  const isWorker = user.role === ROLES.WORKER;

  useEffect(() => {
    workflowApi.submissions({ page, per_page: 20 }).then(setData).catch((e) => setError(errorMessage(e)));
  }, [page]);

  return (
    <div className={isWorker ? "worker-page" : undefined}>
      <div className="page-header">
        <h1>My photos</h1>
        <Link to="/upload" className={isWorker ? "btn btn-big" : "btn"}>Upload photo</Link>
      </div>
      <Alert>{error}</Alert>
      {data && data.items.length === 0 && <div className="card muted center">You have not uploaded any photos yet.</div>}
      <ul className={isWorker ? "subs subs-big" : "subs"}>
        {data?.items.map(({ image, workflow, project }) => {
          const [text, cls] = SIMPLE_STATUS[workflow.step] || ["Waiting for review", "sub-wait"];
          return (
            <li key={image.id} className={`card sub ${image.id === highlight ? "sub-highlight" : ""}`}>
              <AuthImage src={image.thumbnail_url} alt={`${image.stage_label} photo`} className="sub-thumb" />
              <div>
                <div className={`sub-status ${cls}`}><span className="sub-mark" aria-hidden="true" />{text}</div>
                <div><strong>{project.name}</strong> · {image.area_name} · {image.stage_label}</div>
                <div className="small muted">{new Date(image.uploaded_at).toLocaleString("en-IN")}</div>
                {workflow.step === "rejected" && image.status_note && (
                  <div className="sub-reason">Reason: {image.status_note}</div>
                )}
                {!isWorker && <div className="small muted">{workflow.label}</div>}
              </div>
            </li>
          );
        })}
      </ul>
      {data && <Pagination page={data.page} pages={data.pages} onChange={setPage} />}
    </div>
  );
}
