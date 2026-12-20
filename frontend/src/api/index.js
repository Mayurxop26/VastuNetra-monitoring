import api, { tokenStore } from "./client";

export const authApi = {
  register: (data) => api.post("/auth/register", data).then((r) => r.data),
  login: (email, password) => api.post("/auth/login", { email, password }).then((r) => r.data),
  me: () => api.get("/auth/me").then((r) => r.data.user),
  setPreferences: (prefs) => api.patch("/auth/me/preferences", prefs).then((r) => r.data.user),
  logout: () => api.post("/auth/logout", { refresh_token: tokenStore.getRefresh() }),
};

export const usersApi = {
  list: (params) => api.get("/users", { params }).then((r) => r.data),
  create: (data) => api.post("/users", data).then((r) => r.data.user),
  update: (id, data) => api.patch(`/users/${id}`, data).then((r) => r.data.user),
  changeRole: (id, role) => api.patch(`/users/${id}/role`, { role }).then((r) => r.data.user),
  setActive: (id, is_active) => api.patch(`/users/${id}/status`, { is_active }).then((r) => r.data.user),
};

/** Paths like "/api/images/1/file" -> relative to the axios baseURL. */
const apiPath = (url) => url.replace(/^\/api/, "");

export const imagesApi = {
  rules: () => api.get("/images/rules").then((r) => r.data),
  upload: (areaId, { stage, previousStage, current, previous }, onProgress) => {
    const form = new FormData();
    form.append("stage", stage);
    if (previousStage) form.append("previous_stage", previousStage);
    form.append("current", current);
    if (previous) form.append("previous", previous);
    return api
      .post(`/areas/${areaId}/images`, form, {
        onUploadProgress: (e) => onProgress?.(e.total ? Math.round((e.loaded / e.total) * 100) : null),
      })
      .then((r) => r.data);
  },
  list: (areaId, params) => api.get(`/areas/${areaId}/images`, { params }).then((r) => r.data),
  baseline: (areaId) => api.get(`/areas/${areaId}/baseline`).then((r) => r.data),
  get: (id) => api.get(`/images/${id}`).then((r) => r.data),
  review: (id, status, note) => api.patch(`/images/${id}/status`, { status, note: note || null }).then((r) => r.data.image),
  comparisons: (areaId) => api.get(`/areas/${areaId}/comparisons`).then((r) => r.data.items),
  /** Protected files need the auth header, so they are fetched as blobs. */
  blob: (url) => api.get(apiPath(url), { responseType: "blob" }).then((r) => r.data),
};

/** Module 4 - AI analysis (runs in the background worker). */
export const analysisApi = {
  start: (comparisonId) => api.post(`/comparisons/${comparisonId}/analysis`).then((r) => r.data.job),
  forComparison: (comparisonId) => api.get(`/comparisons/${comparisonId}/analysis`).then((r) => r.data),
  job: (jobId) => api.get(`/analysis/jobs/${jobId}`).then((r) => r.data.job),
  result: (resultId) => api.get(`/analysis/results/${resultId}`).then((r) => r.data.result),
};

/** Module 5 - image authenticity, review queue and audit log. */
export const authenticityApi = {
  forImage: (imageId) => api.get(`/images/${imageId}/authenticity`).then((r) => r.data),
  rerun: (imageId) => api.post(`/images/${imageId}/authenticity`).then((r) => r.data.job),
  report: (reportId) => api.get(`/authenticity/reports/${reportId}`).then((r) => r.data.report),
  review: (reportId, decision, note) =>
    api.post(`/authenticity/reports/${reportId}/review`, { decision, note: note || null }).then((r) => r.data.report),
  queue: (params) => api.get("/authenticity/review-queue", { params }).then((r) => r.data),
  projectAuditLog: (projectId, params) => api.get(`/projects/${projectId}/audit-log`, { params }).then((r) => r.data),
};

export const projectsApi = {
  getArea: (areaId) => api.get(`/areas/${areaId}`).then((r) => r.data.area),
  meta: () => api.get("/projects/meta").then((r) => r.data),
  list: (params) => api.get("/projects", { params }).then((r) => r.data),
  get: (id) => api.get(`/projects/${id}`).then((r) => r.data.project),
  create: (data) => api.post("/projects", data).then((r) => r.data.project),
  update: (id, data) => api.patch(`/projects/${id}`, data).then((r) => r.data.project),
  cancel: (id) => api.delete(`/projects/${id}`).then((r) => r.data.project),

  addArea: (projectId, data) => api.post(`/projects/${projectId}/areas`, data).then((r) => r.data.area),
  updateArea: (areaId, data) => api.patch(`/areas/${areaId}`, data).then((r) => r.data.area),
  deleteArea: (areaId) => api.delete(`/areas/${areaId}`),
  setStageStatus: (areaId, stage, status) =>
    api.patch(`/areas/${areaId}/stages/${stage}`, { status }).then((r) => r.data),
  setWeights: (areaId, weights) => api.put(`/areas/${areaId}/stage-weights`, { weights }).then((r) => r.data.area),

  members: (projectId) => api.get(`/projects/${projectId}/members`).then((r) => r.data.items),
  assignable: (projectId, search) =>
    api.get(`/projects/${projectId}/assignable-users`, { params: { search } }).then((r) => r.data.items),
  addMember: (projectId, user_id, project_role) =>
    api.post(`/projects/${projectId}/members`, { user_id, project_role: project_role || null }).then((r) => r.data.member),
  removeMember: (projectId, userId) => api.delete(`/projects/${projectId}/members/${userId}`),
};

/** Home dashboard (demo phase). */
export const dashboardApi = {
  get: () => api.get("/dashboard").then((r) => r.data),
};

/** Module 6 - photo workflow, review inbox, timelines, progress roll-up, schedule. */
export const workflowApi = {
  inbox: (params) => api.get("/reviews/inbox", { params }).then((r) => r.data),
  forImage: (imageId) => api.get(`/images/${imageId}/workflow`).then((r) => r.data),
  review: (imageId, { decision, note, stageUpdate }) =>
    api.post(`/images/${imageId}/review`, { decision, note: note || null, stage_update: stageUpdate || null })
      .then((r) => r.data),
  submissions: (params) => api.get("/me/submissions", { params }).then((r) => r.data),
  timeline: (areaId, order) => api.get(`/areas/${areaId}/timeline`, { params: { order } }).then((r) => r.data),
  progress: (projectId) => api.get(`/projects/${projectId}/progress`).then((r) => r.data),
  delays: (projectId) => api.get(`/projects/${projectId}/delays`).then((r) => r.data),
  setPlan: (areaId, stage, plan) => api.patch(`/areas/${areaId}/stages/${stage}/plan`, plan).then((r) => r.data.stage),
};

export const notificationsApi = {
  list: (params) => api.get("/notifications", { params }).then((r) => r.data),
  unreadCount: () => api.get("/notifications/unread-count").then((r) => r.data.unread_count),
  read: (id) => api.post(`/notifications/${id}/read`).then((r) => r.data.notification),
  readAll: () => api.post("/notifications/read-all").then((r) => r.data.marked),
};

/** Module 7 - finance. Money values are strings like "18500.00" (INR). */
export const financeApi = {
  summary: (projectId) => api.get(`/projects/${projectId}/finance/summary`).then((r) => r.data),
  budget: (projectId) => api.get(`/projects/${projectId}/budget`).then((r) => r.data),
  saveBudget: (projectId, lines) => api.put(`/projects/${projectId}/budget`, { lines }).then((r) => r.data),
  options: (projectId) => api.get(`/projects/${projectId}/finance/options`).then((r) => r.data),
  create: (projectId, formData) =>
    api.post(`/projects/${projectId}/transactions`, formData).then((r) => r.data.transaction),
  list: (params) => api.get("/finance/transactions", { params }).then((r) => r.data),
  get: (id) => api.get(`/finance/transactions/${id}`).then((r) => r.data.transaction),
  update: (id, data) => api.patch(`/finance/transactions/${id}`, data).then((r) => r.data.transaction),
  approve: (id, note) => api.post(`/finance/transactions/${id}/approve`, note ? { note } : {}).then((r) => r.data.transaction),
  reject: (id, note) => api.post(`/finance/transactions/${id}/reject`, { note }).then((r) => r.data.transaction),
  approvals: (params) => api.get("/finance/approvals", { params }).then((r) => r.data),
  myPayments: () => api.get("/finance/my-payments").then((r) => r.data),
  uploadReceipt: (id, file) => {
    const form = new FormData();
    form.append("receipt", file);
    return api.post(`/finance/transactions/${id}/receipt`, form).then((r) => r.data.transaction);
  },
  receipt: (id) => api.get(`/finance/transactions/${id}/receipt`, { responseType: "blob" }).then((r) => r.data),
  vendors: (params) => api.get("/vendors", { params }).then((r) => r.data),
  createVendor: (data) => api.post("/vendors", data).then((r) => r.data.vendor),
  updateVendor: (id, data) => api.patch(`/vendors/${id}`, data).then((r) => r.data.vendor),
};

/** Module 8 - chart data, PDF reports, transaction export. Files come back as blobs (auth header needed). */
export const reportsApi = {
  analytics: (projectId) => api.get(`/projects/${projectId}/analytics`).then((r) => r.data),
  pdf: (projectId, kind) => api.get(`/projects/${projectId}/reports/${kind}.pdf`, { responseType: "blob" }),
  exportTransactions: (params) => api.get("/finance/transactions/export", { params, responseType: "blob" }),
};

/** Ask VastuNetra - English text chat assistant (read-only, answers only from real data). */
export const assistantApi = {
  status: () => api.get("/assistant/status").then((r) => r.data),
  ask: (text, { context = null, intent = null } = {}) =>
    api.post("/assistant/ask", { text, context, intent }).then((r) => r.data),
};
