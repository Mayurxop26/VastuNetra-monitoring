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

/** Exact rupees with paise, Indian grouping: "1234567.5" -> "₹12,34,567.50". */
export function formatMoney(value) {
  if (value === null || value === undefined || value === "") return "-";
  const n = Number(value);
  if (Number.isNaN(n)) return "-";
  return n.toLocaleString("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export const FINANCE_CATEGORIES = {
  material: "Material",
  labour: "Labour",
  equipment: "Equipment",
  subcontractor: "Subcontractor",
  overheads: "Overheads",
  other: "Other",
};

export const PAYMENT_MODES = {
  cash: "Cash",
  bank_transfer: "Bank transfer",
  upi: "UPI",
  cheque: "Cheque",
  card: "Card",
  other: "Other",
};

export const TXN_STATUS_LABELS = { pending: "Pending", approved: "Approved", rejected: "Rejected" };

export const BUDGET_STATUS_LABELS = {
  ok: "OK",
  near: "Near limit",
  over: "Over budget",
  no_budget: "No budget set",
  none: "-",
};

export const STAGE_NAMES = {
  excavation: "Excavation",
  foundation: "Foundation",
  rcc_structure: "RCC / Structure",
  brickwork: "Brickwork",
  plastering: "Plastering",
  flooring: "Flooring",
  painting: "Painting",
  finishing: "Finishing",
};

/** Server timestamps are UTC; SQLite drops the offset, so treat a bare ISO time as UTC before showing local time. */
export function formatDateTime(iso) {
  if (!iso) return "–";
  const withZone = /[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`;
  return new Date(withZone).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}
