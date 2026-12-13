export const PROJECT_STATUS_LABELS = {
  planning: "Planning",
  active: "Active",
  on_hold: "On hold",
  completed: "Completed",
  cancelled: "Cancelled",
};

export const STAGE_STATUS_LABELS = {
  not_started: "Not started",
  in_progress: "In progress",
  completed: "Completed",
  verified: "Verified",
};

export const IMAGE_STATUS_LABELS = {
  pending_analysis: "Pending analysis",
  analysed: "Analysed",
  flagged: "Flagged",
  approved: "Approved",
};

export const AREA_TYPE_LABELS = {
  room: "Room",
  bathroom: "Bathroom",
  kitchen: "Kitchen",
  staircase: "Staircase",
  exterior: "Exterior",
  common: "Common area",
  other: "Other",
};

export function formatINR(value) {
  const n = Number(value);
  if (Number.isNaN(n)) return "-";
  return n.toLocaleString("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
}

export function formatDate(iso) {
  if (!iso) return "-";
  return new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
