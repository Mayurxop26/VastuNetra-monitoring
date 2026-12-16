import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import ProtectedRoute from "./components/ProtectedRoute";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import { ForbiddenPage, NotFoundPage } from "./pages/StatusPages";
import UserManagementPage from "./pages/admin/UserManagementPage";
import ProjectListPage from "./pages/projects/ProjectListPage";
import ProjectDetailPage from "./pages/projects/ProjectDetailPage";
import ProjectFormPage from "./pages/projects/ProjectFormPage";
import AreaGalleryPage from "./pages/images/AreaGalleryPage";
import UploadPage from "./pages/images/UploadPage";
import AiVerificationPage from "./pages/images/AiVerificationPage";
import ReviewQueuePage from "./pages/review/ReviewQueuePage";
import ReviewInboxPage from "./pages/review/ReviewInboxPage";
import AreaTimelinePage from "./pages/images/AreaTimelinePage";
import MySubmissionsPage from "./pages/images/MySubmissionsPage";
import { ROLES } from "./utils/roles";
import DashboardPage from "./pages/DashboardPage";
import ReportsPage from "./pages/reports/ReportsPage";
import FinancePage from "./pages/finance/FinancePage";
import MyPaymentsPage from "./pages/finance/MyPaymentsPage";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
        <Route index element={<DashboardPage />} />
        <Route path="projects" element={<ProjectListPage />} />
        <Route path="projects/:id" element={<ProjectDetailPage />} />
        <Route path="upload" element={<UploadPage />} />
        <Route path="areas/:areaId/images" element={<AreaGalleryPage />} />
        <Route path="areas/:areaId/timeline" element={<AreaTimelinePage />} />
        <Route path="my-submissions" element={<MySubmissionsPage />} />
        <Route element={<ProtectedRoute roles={[ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER]} />}>
          <Route path="reviews" element={<ReviewInboxPage />} />
          <Route path="ai-verification" element={<AiVerificationPage />} />
        </Route>
        <Route element={<ProtectedRoute roles={[ROLES.ADMIN, ROLES.PROJECT_MANAGER]} />}>
          <Route path="projects/new" element={<ProjectFormPage />} />
          <Route path="projects/:id/edit" element={<ProjectFormPage />} />
          <Route path="review" element={<ReviewQueuePage />} />
          <Route path="finance" element={<ProtectedRoute roles={[ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER]}><FinancePage /></ProtectedRoute>} />
          <Route path="my-payments" element={<MyPaymentsPage />} />
          <Route path="reports" element={<ProtectedRoute roles={[ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER]}><ReportsPage /></ProtectedRoute>} />
        </Route>
        <Route element={<ProtectedRoute roles={[ROLES.ADMIN]} />}>
          <Route path="admin/users" element={<UserManagementPage />} />
          <Route path="admin/users/new" element={<UserManagementPage />} />
        </Route>
        <Route path="forbidden" element={<ForbiddenPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
