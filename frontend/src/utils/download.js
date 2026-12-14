/** Save an axios blob response as a file, using the server's filename when it sends one. */
export function saveResponse(response, fallbackName) {
  const header = response.headers?.["content-disposition"] || "";
  const match = /filename="?([^";]+)"?/i.exec(header);
  const name = match ? match[1] : fallbackName;
  const url = URL.createObjectURL(response.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
  return name;
}

/** Error responses of blob requests arrive as a Blob too: read the JSON message out of it. */
export async function blobErrorMessage(error, fallback = "Download failed. Please try again.") {
  const data = error?.response?.data;
  if (data instanceof Blob) {
    try {
      return JSON.parse(await data.text())?.error?.message || fallback;
    } catch {
      return fallback;
    }
  }
  if (error?.request && !error.response) return "Cannot reach the server. Is the backend running?";
  return error?.response?.data?.error?.message || fallback;
}
