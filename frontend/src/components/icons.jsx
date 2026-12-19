/** A few line icons, drawn for the Worker screens where pictures help more than words. */
const base = { width: 24, height: 24, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8,
  strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true, focusable: false };

export const CameraIcon = () => (
  <svg {...base}><path d="M4 8.5h3l1.6-2.5h6.8L17 8.5h3v10H4z" /><circle cx="12" cy="13.2" r="3.4" /></svg>
);
export const PhotosIcon = () => (
  <svg {...base}><rect x="3.5" y="5" width="17" height="14" rx="1" /><path d="m3.5 16 5-5 4 4 2.5-2.5 5.5 5" /><circle cx="15.5" cy="9" r="1.3" /></svg>
);
export const RupeeIcon = () => (
  <svg {...base}><path d="M7 5h10M7 9h10M7 5h3.5a4 4 0 0 1 0 8H7l7 6" /></svg>
);
