import api, { tokenStore } from "./client";

export const authApi = {
  register: (data) => api.post("/auth/register", data).then((r) => r.data),
  login: (email, password) => api.post("/auth/login", { email, password }).then((r) => r.data),
  me: () => api.get("/auth/me").then((r) => r.data.user),
  logout: () => api.post("/auth/logout", { refresh_token: tokenStore.getRefresh() }),
};

export const usersApi = {
  list: (params) => api.get("/users", { params }).then((r) => r.data),
  create: (data) => api.post("/users", data).then((r) => r.data.user),
  changeRole: (id, role) => api.patch(`/users/${id}/role`, { role }).then((r) => r.data.user),
  setActive: (id, is_active) => api.patch(`/users/${id}/status`, { is_active }).then((r) => r.data.user),
};

export const projectsApi = {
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
