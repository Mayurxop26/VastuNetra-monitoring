import { useEffect, useState } from "react";
import { imagesApi } from "../api";

/** <img> for protected API files: fetched with the auth header, shown from memory. */
export default function AuthImage({ src, alt, className, ...rest }) {
  const [objectUrl, setObjectUrl] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let url = null;
    let cancelled = false;
    setFailed(false);
    imagesApi
      .blob(src)
      .then((blob) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setObjectUrl(url);
      })
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [src]);

  if (failed) return <div className={`img-placeholder ${className || ""}`}>Image unavailable</div>;
  if (!objectUrl) return <div className={`img-placeholder ${className || ""}`}>Loading…</div>;
  return <img src={objectUrl} alt={alt} className={className} {...rest} />;
}
