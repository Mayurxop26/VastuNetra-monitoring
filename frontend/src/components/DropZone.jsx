import { useEffect, useId, useRef, useState } from "react";
import { checkFileBasics, checkResolution, formatBytes } from "../utils/imageCheck";

/**
 * Drag-and-drop / browse / camera picker for one photo, with preview.
 * Calls onChange(file | null). `error` shows a server-side error for this file.
 * `cameraOnly`: only the "Take photo" button – no file browsing and no drag-and-drop (site photos must be taken now).
 */
export default function DropZone({ label, hint, file, onChange, rules, error, big = false, cameraOnly = false }) {
  const inputId = useId();
  const cameraRef = useRef(null);
  const browseRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState("");
  const [preview, setPreview] = useState(null);

  useEffect(() => {
    if (!file) {
      setPreview(null);
      return undefined;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const accept = async (picked) => {
    if (!picked) return;
    const basic = checkFileBasics(picked, rules);
    if (basic) {
      setLocalError(basic);
      onChange(null);
      return;
    }
    setLocalError("");
    onChange(picked);
    const resolution = await checkResolution(picked, rules);
    if (resolution) {
      setLocalError(resolution);
      onChange(null);
    }
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    if (cameraOnly) return;
    accept(e.dataTransfer.files?.[0]);
  };

  const shownError = localError || error;
  const exts = rules.allowed_extensions.map((x) => `.${x}`).join(",");

  return (
    <div className={`dropzone-wrap ${big ? "dropzone-big" : ""}`}>
      <div className="dropzone-label">{label}</div>
      <div
        className={`dropzone ${dragging ? "dragging" : ""} ${shownError ? "has-error" : ""}`}
        onDragOver={(e) => { e.preventDefault(); if (!cameraOnly) setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        data-testid={`dropzone-${label}`}
      >
        {file && preview ? (
          <div className="dropzone-preview">
            <img src={preview} alt={`${label} preview`} />
            <div className="small">{file.name} · {formatBytes(file.size)}</div>
            <button type="button" className="btn btn-sm btn-light" onClick={() => { onChange(null); setLocalError(""); }}>
              Remove
            </button>
          </div>
        ) : (
          <div className="dropzone-empty">
            <div className="muted">{hint || (cameraOnly ? "Take the photo now" : "Drag a photo here")}</div>
            <div className="dropzone-buttons">
              <button type="button" className="btn" onClick={() => cameraRef.current?.click()}>Take photo</button>
              {!cameraOnly && (
                <button type="button" className="btn btn-light" onClick={() => browseRef.current?.click()}>Choose file</button>
              )}
            </div>
          </div>
        )}
        {/* capture="environment" opens the rear camera on phones */}
        <input ref={cameraRef} type="file" accept="image/*" capture="environment" hidden aria-label={`${label} camera`}
               onChange={(e) => { accept(e.target.files?.[0]); e.target.value = ""; }} />
        {!cameraOnly && (
          <input ref={browseRef} id={inputId} type="file" accept={exts} hidden aria-label={`${label} file`}
                 onChange={(e) => { accept(e.target.files?.[0]); e.target.value = ""; }} />
        )}
      </div>
      {shownError && <div className="field-error" role="alert">{shownError}</div>}
    </div>
  );
}
