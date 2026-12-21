import { Navigate, Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { BrandingPage } from "./pages/BrandingPage";
import { RequireAuth } from "./components/RequireAuth";
import { RequireRole } from "./components/RequireRole";
import { DashboardPage } from "./pages/DashboardPage";
import { DepartmentFormPage, EditDepartmentPage } from "./pages/DepartmentFormPage";
import { DepartmentsPage } from "./pages/DepartmentsPage";
import { LoginPage } from "./pages/LoginPage";
import { PayrollPage } from "./pages/PayrollPage";
import { PeoplePage } from "./pages/PeoplePage";
import { RecruitmentPage } from "./pages/RecruitmentPage";
import { UsersPage } from "./pages/UsersPage";
import { EditPersonPage, PersonFormPage } from "./pages/PersonFormPage";
import { ProfilePage } from "./pages/ProfilePage";

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route
            path="/people"
            element={
              <RequireRole area="people">
                <PeoplePage />
              </RequireRole>
            }
          />
          {/* Adding or editing a profile is for admins only; anyone can view one. */}
          <Route
            path="/people/new"
            element={
              <RequireRole area="profiles">
                <PersonFormPage />
              </RequireRole>
            }
          />
          <Route
            path="/people/:id"
            element={
              <RequireRole area="people">
                <ProfilePage />
              </RequireRole>
            }
          />
          <Route
            path="/people/:id/edit"
            element={
              <RequireRole area="profiles">
                <EditPersonPage />
              </RequireRole>
            }
          />
          {/* Old links and bookmarks */}
          <Route path="/employees" element={<Navigate to="/people" replace />} />
          <Route
            path="/departments"
            element={
              <RequireRole area="departments">
                <DepartmentsPage />
              </RequireRole>
            }
          />
          <Route
            path="/departments/new"
            element={
              <RequireRole area="manageDepartments">
                <DepartmentFormPage />
              </RequireRole>
            }
          />
          <Route
            path="/departments/:id/edit"
            element={
              <RequireRole area="manageDepartments">
                <EditDepartmentPage />
              </RequireRole>
            }
          />
          <Route
            path="/payroll"
            element={
              <RequireRole area="payroll">
                <PayrollPage />
              </RequireRole>
            }
          />
          <Route
            path="/recruitment"
            element={
              <RequireRole area="recruitment">
                <RecruitmentPage />
              </RequireRole>
            }
          />
          <Route
            path="/settings/users"
            element={
              <RequireRole area="users">
                <UsersPage />
              </RequireRole>
            }
          />
          <Route
            path="/settings/branding"
            element={
              <RequireRole area="branding">
                <BrandingPage />
              </RequireRole>
            }
          />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
