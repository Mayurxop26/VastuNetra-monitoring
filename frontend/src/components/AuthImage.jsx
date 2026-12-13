import { useEffect, useState } from "react";
import { imagesApi } from "../api";

/** <img> for protected API files: fetched with the auth header, shown from memory.
 *  The loaded file is tied to the src it came from, so a new src/label never shows the old picture. */
export default function AuthImage({ src, alt, className, ...rest }) {
  const [loaded, setLoaded] = useState({ src: null, url: null });
  const [failedSrc, setFailedSrc] = useState(null);

  useEffect(() => {
    let url = null;
    let cancelled = false;
    imagesApi
      .blob(src)
      .then((blob) => {
        if (cancelled) return;
        url = URL.createObjectURL(blob);
        setLoaded({ src, url });
      })
      .catch(() => !cancelled && setFailedSrc(src));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [src]);

  if (failedSrc === src) return <div className={`img-placeholder ${className || ""}`}>Image unavailable</div>;
  if (loaded.src !== src || !loaded.url) return <div className={`img-placeholder ${className || ""}`}>Loading…</div>;
  return <img src={loaded.url} alt={alt} className={className} {...rest} />;
}
