/**
 * "Strata": VastuNetra's visual signature. A building rises in layers, so progress is drawn as layers too.
 * Every stage has the colour of its material (earth, PCC, concrete, brick, lime plaster, kota stone, paint, granite)
 * and keeps that colour everywhere in the app. Only real figures are drawn; missing data is shown as missing.
 */

export const STAGE_ORDER = ["excavation", "foundation", "rcc_structure", "brickwork", "plastering", "flooring", "painting", "finishing"];

export const STAGE_MATERIAL = {
  excavation: "Murrum earth",
  foundation: "PCC",
  rcc_structure: "Concrete and rebar",
  brickwork: "Brick",
  plastering: "Lime plaster",
  flooring: "Kota stone",
  painting: "Paint",
  finishing: "Granite and fittings",
};

const SHORT = {
  excavation: "Excavation", foundation: "Foundation", rcc_structure: "RCC", brickwork: "Brickwork",
  plastering: "Plaster", flooring: "Flooring", painting: "Painting", finishing: "Finishing",
};

const STATUS_WORDS = { not_started: "not started", in_progress: "in progress", completed: "completed", verified: "verified" };

/** Small square of the eight strata: the brand mark. */
export function StrataMark({ size = 26 }) {
  return (
    <svg className="strata-mark" width={size} height={size} viewBox="0 0 26 26" aria-hidden="true" focusable="false">
      {[...STAGE_ORDER].reverse().map((s, i) => (
        <rect key={s} x="0" y={i * 3.25} width="26" height="3.25" style={{ fill: `var(--st-${s})` }} />
      ))}
    </svg>
  );
}

/** A dot in a stage's material colour, for lists and legends. */
export function StageChip({ stage, label }) {
  return (
    <span className="stage-chip">
      <span className="stage-dot" style={{ background: `var(--st-${stage})` }} aria-hidden="true" />
      {label ?? SHORT[stage] ?? stage}
    </span>
  );
}

/**
 * One area's eight stages as a horizontal stratum. Each segment is as wide as the stage's planned weight:
 * verified = solid, completed = solid with a gap line, in progress = half filled, not started = empty.
 * This is the manually reported status (Module 2), never an AI figure.
 */
export function StageStrata({ stages, compact = false, label }) {
  if (!stages?.length) return null;
  const ordered = [...stages].sort((a, b) => STAGE_ORDER.indexOf(a.stage) - STAGE_ORDER.indexOf(b.stage));
  const current = ordered.find((s) => s.status === "in_progress")
    || ordered.find((s) => s.status === "not_started");
  const summary = ordered.map((s) => `${s.label || SHORT[s.stage]} ${STATUS_WORDS[s.status] || s.status}`).join(", ");
  return (
    <div className={`strata ${compact ? "strata-compact" : ""}`}>
      <div className="strata-bar" role="img" aria-label={`${label ? `${label}: ` : ""}${summary}`}>
        {ordered.map((s) => (
          <span key={s.stage} className={`strata-seg strata-${s.status}`}
                style={{ flexGrow: Math.max(Number(s.weight_percent) || 0, 1), "--c": `var(--st-${s.stage})` }}
                title={`${s.label || SHORT[s.stage]} · ${s.weight_percent}% of the area · ${STATUS_WORDS[s.status] || s.status}`} />
        ))}
      </div>
      {!compact && (
        <div className="strata-caption">
          {current
            ? <><StageChip stage={current.stage} label={current.label || SHORT[current.stage]} /> <span className="muted">{STATUS_WORDS[current.status]}</span></>
            : <span className="muted">All stages done</span>}
        </div>
      )}
    </div>
  );
}

const pctText = (v) => (v === null || v === undefined ? "–" : `${v}%`);

/**
 * A project's three readings on one level line, never mixed:
 * verified (solid), reported by the site team (hatched) and the AI estimate (a marker, with its confidence).
 */
export function LevelLine({ verified, reported, ai, aiConfidence, aiNeedsReview, size = "md", showAi = true, readings = true }) {
  const clamp = (v) => Math.max(0, Math.min(100, Number(v)));
  const has = (v) => v !== null && v !== undefined;
  const parts = [`Verified ${pctText(verified)}`, `reported ${pctText(reported)}`];
  if (showAi) parts.push(`AI estimate ${pctText(ai)}`);
  return (
    <div className={`level level-${size}`}>
      <div className="level-track" role="img" aria-label={parts.join(", ")}>
        {has(reported) && <span className="level-reported" style={{ width: `${clamp(reported)}%` }} />}
        {has(verified) && <span className="level-verified" style={{ width: `${clamp(verified)}%` }} />}
        {showAi && has(ai) && (
          <span className={`level-ai ${aiNeedsReview ? "level-ai-review" : ""}`} style={{ left: `${clamp(ai)}%` }} />
        )}
      </div>
      {size === "lg" && (
        <div className="level-scale" aria-hidden="true">{[0, 25, 50, 75, 100].map((t) => <span key={t} style={{ left: `${t}%` }}>{t}</span>)}</div>
      )}
      {readings && <dl className="level-readings">
        <div><dt><span className="key key-verified" aria-hidden="true" />Verified</dt><dd>{pctText(verified)}</dd></div>
        <div><dt><span className="key key-reported" aria-hidden="true" />Reported</dt><dd>{pctText(reported)}</dd></div>
        {showAi && <div>
          <dt><span className="key key-ai" aria-hidden="true" />AI estimate</dt>
          <dd>{pctText(ai)}{has(ai) && has(aiConfidence) && <span className="level-conf"> at {Math.round(aiConfidence * 100)}% confidence</span>}</dd>
        </div>}
      </dl>}
    </div>
  );
}

/** The eight materials as a legend, used where strata appear. */
export function StrataLegend() {
  return (
    <ul className="strata-legend" aria-label="Stage colours">
      {STAGE_ORDER.map((s) => <li key={s}><StageChip stage={s} /></li>)}
    </ul>
  );
}
