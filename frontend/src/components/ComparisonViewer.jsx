import { useEffect, useRef, useState } from "react";
import { analysisApi } from "../api";
import { errorMessage } from "../api/client";
import AuthImage from "./AuthImage";
import { Alert } from "./ui";

const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

/** Before/after slider. Drag with mouse or finger; the range input below works with the keyboard. */
export function BeforeAfterSlider({ beforeSrc, afterSrc, aspect, beforeLabel = "Before", afterLabel = "After" }) {
  const [pos, setPos] = useState(50);
  const box = useRef(null);
  const dragging = useRef(false);

  const moveTo = (clientX) => {
    const rect = box.current?.getBoundingClientRect();
    if (!rect || rect.width === 0) return;
    setPos(Math.round(Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100))));
  };
  const down = (e) => {
    dragging.current = true;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    moveTo(e.clientX);
  };
  const move = (e) => dragging.current && moveTo(e.clientX);
  const up = () => { dragging.current = false; };

  return (
    <div className="slider-wrap">
      <div className="ba-slider" ref={box} style={{ aspectRatio: aspect || "4 / 3" }} data-testid="ba-slider"
           onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}>
        <AuthImage src={afterSrc} alt={afterLabel} className="ba-img" draggable={false} />
        <div className="ba-before" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }} data-testid="ba-before">
          <AuthImage src={beforeSrc} alt={beforeLabel} className="ba-img" draggable={false} />
        </div>
        <div className="ba-handle" style={{ left: `${pos}%` }} aria-hidden="true"><span>⇔</span></div>
        <span className="ba-tag ba-tag-left">{beforeLabel}</span>
        <span className="ba-tag ba-tag-right">{afterLabel}</span>
      </div>
      <input type="range" min="0" max="100" value={pos} onChange={(e) => setPos(Number(e.target.value))}
             aria-label="Slider position: left shows before, right shows after" className="ba-range" />
    </div>
  );
}

/** Comparison viewer: side by side or slider, with the change heatmap or segmentation overlay. */
export default function ComparisonViewer({ comparison }) {
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [mode, setMode] = useState("slider");
  const [overlay, setOverlay] = useState(null); // null | "heatmap" | "segmentation"

  useEffect(() => {
    analysisApi.forComparison(comparison.id).then(setState).catch((e) => setError(errorMessage(e)));
  }, [comparison.id]);

  const result = state?.result;
  const prev = comparison.previous_image;
  const cur = comparison.current_image;
  const aligned = Boolean(result?.aligned_previous_url);
  const beforeSrc = result?.aligned_previous_url || prev.file_url;
  const overlaySrc = overlay === "heatmap" ? result?.heatmap_url : overlay === "segmentation" ? result?.segmentation_url : null;
  const afterSrc = overlaySrc || cur.file_url;
  const size = result?.overlay_size;
  const aspect = size ? `${size[0]} / ${size[1]}` : cur.width && cur.height ? `${cur.width} / ${cur.height}` : undefined;
  // "aligned" only when the AI really aligned the photos; otherwise the saved image is just resized.
  const prevLabel = !aligned ? "Previous"
    : result?.change_summary?.alignment_success ? "Previous (aligned)" : "Previous (resized, not aligned)";
  const toggle = (name) => setOverlay(overlay === name ? null : name);
  const afterLabel = overlay === "heatmap" ? "Current + changes" : overlay === "segmentation" ? "Current + surfaces" : "Current";

  return (
    <div className="viewer" aria-label="Comparison viewer">
      <div className="viewer-bar">
        <div className="seg-buttons" role="group" aria-label="View mode">
          <button className={mode === "slider" ? "btn btn-sm" : "btn btn-sm btn-light"} aria-pressed={mode === "slider"}
                  onClick={() => setMode("slider")}>Slider</button>
          <button className={mode === "side" ? "btn btn-sm" : "btn btn-sm btn-light"} aria-pressed={mode === "side"}
                  onClick={() => setMode("side")}>Side by side</button>
        </div>
        <div className="seg-buttons" role="group" aria-label="Overlays">
          <button className={overlay === "heatmap" ? "btn btn-sm" : "btn btn-sm btn-light"} aria-pressed={overlay === "heatmap"}
                  disabled={!result} onClick={() => toggle("heatmap")}>Change heatmap</button>
          <button className={overlay === "segmentation" ? "btn btn-sm" : "btn btn-sm btn-light"}
                  aria-pressed={overlay === "segmentation"} disabled={!result?.segmentation_url}
                  onClick={() => toggle("segmentation")}>Segmentation</button>
        </div>
        {result && (
          <span className="small">
            AI: <strong>{result.detected_stage_label || "no stage recognised"}</strong> · confidence {pct(result.confidence)}
            {result.needs_manual_review && <strong className="warn-text"> · Requires manual verification</strong>}
          </span>
        )}
      </div>
      <Alert>{error}</Alert>
      {state && !result && <p className="small muted">Not analysed yet – the overlays appear after the AI analysis.</p>}
      {result && !aligned && (
        <p className="small muted">This result was analysed before the viewer images existed: photos are not aligned and
          there is no segmentation overlay. Re-run the analysis to get them.</p>
      )}
      {result && aligned && !result.change_summary?.alignment_success && (
        <p className="small muted">The photos could not be aligned automatically ({result.change_summary?.alignment_reason}); the
          previous photo is only resized.</p>
      )}

      {mode === "slider" ? (
        <BeforeAfterSlider beforeSrc={beforeSrc} afterSrc={afterSrc} aspect={aspect}
                           beforeLabel={prevLabel} afterLabel={afterLabel} />
      ) : (
        <div className="side-by-side">
          <figure>
            <AuthImage src={beforeSrc} alt="Previous photo" className="side-img" style={{ aspectRatio: aspect }} />
            <figcaption className="small">{prevLabel} · {prev.stage_label}</figcaption>
          </figure>
          <figure>
            <AuthImage src={afterSrc} alt={afterLabel} className="side-img" style={{ aspectRatio: aspect }} />
            <figcaption className="small">{afterLabel} · {cur.stage_label}</figcaption>
          </figure>
        </div>
      )}
      {overlay === "segmentation" && result?.segmentation_legend && (
        <ul className="legend" aria-label="Segmentation colours">
          {Object.entries(result.segmentation_legend).map(([name, colour]) => (
            <li key={name}><span className="swatch" style={{ background: colour }} />{name}</li>
          ))}
        </ul>
      )}
      {overlay === "heatmap" && (
        <p className="small muted">Red = most change, blue = little change. Numbered boxes are the largest changed regions.</p>
      )}
    </div>
  );
}
