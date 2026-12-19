import { Link } from "react-router-dom";
import { STAGE_MATERIAL, STAGE_ORDER, StrataMark } from "./strata";

const NAMES = {
  excavation: "Excavation", foundation: "Foundation", rcc_structure: "RCC frame", brickwork: "Brickwork",
  plastering: "Plastering", flooring: "Flooring", painting: "Painting", finishing: "Finishing",
};

/** Login and registration: the eight stages as a section through a building, beside the form. */
export default function AuthFrame({ children }) {
  return (
    <div className="auth-page">
      <aside className="auth-side">
        <Link to="/login" className="brand" aria-label="VastuNetra"><StrataMark size={30} /><span>VastuNetra</span></Link>
        <div>
          <h2>Every stage, checked against its photograph.</h2>
          <p>Each site photo is compared with the last approved one. AI suggests the stage with a confidence score,
            checks the photo for edits, and a person signs it off.</p>
        </div>
        <div className="auth-section" aria-hidden="true">
          <div className="auth-layers">
            {STAGE_ORDER.map((s) => <span key={s} className="auth-layer" style={{ "--c": `var(--st-${s})` }} />)}
          </div>
          <ul className="auth-layer-labels">
            {STAGE_ORDER.map((s) => <li key={s}><b>{NAMES[s]}</b>{STAGE_MATERIAL[s]}</li>)}
          </ul>
        </div>
      </aside>
      <div className="auth-main">{children}</div>
    </div>
  );
}
