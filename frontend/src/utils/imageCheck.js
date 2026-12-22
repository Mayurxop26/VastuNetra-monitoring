/**
 * Quick checks in the browser before uploading. The server always re-validates;
 * these only save the user a wasted upload.
 */
export const DEFAULT_RULES = {
  allowed_extensions: ["jpeg", "jpg", "png", "webp"],
  max_bytes: 10 * 1024 * 1024,
  min_long_side: 640,
  min_short_side: 480,
  gps_required: true,
};

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Synchronous checks: extension and size. Returns an error message or null. */
export function checkFileBasics(file, rules = DEFAULT_RULES) {
  const ext = (file.name.split(".").length > 1 ? file.name.split(".").pop() : "").toLowerCase();
  if (!rules.allowed_extensions.includes(ext)) {
    return `Only ${rules.allowed_extensions.join(", ")} files are allowed.`;
  }
  if (file.size === 0) return "The file is empty.";
  if (file.size > rules.max_bytes) {
    return `File is ${formatBytes(file.size)}; the limit is ${formatBytes(rules.max_bytes)}.`;
  }
  return null;
}

/** Async check: decodes the image in the browser and checks its resolution. */
export function checkResolution(file, rules = DEFAULT_RULES) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      const long = Math.max(img.naturalWidth, img.naturalHeight);
      const short = Math.min(img.naturalWidth, img.naturalHeight);
      if (long < rules.min_long_side || short < rules.min_short_side) {
        resolve(`Image is ${img.naturalWidth}x${img.naturalHeight}; minimum is ${rules.min_long_side}x${rules.min_short_side}.`);
      } else {
        resolve(null);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      resolve("This file could not be read as an image.");
    };
    img.src = url;
  });
}
