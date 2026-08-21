import React from "react";
import { Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./lib/AuthContext";
import AppShell from "./modules/layout/AppShell";
import LoginPage from "./modules/auth/LoginPage";
import PipelineMonitorPage from "./modules/datapipeline/PipelineMonitorPage";
import RuleEngineFlowPage from "./modules/rules_engine/RuleEngineFlowPage";
import ResultsBrowserPage from "./modules/analytics/ResultsBrowserPage";
import IntegrationsStubPage from "./modules/integrations/IntegrationsStubPage";

function RequireAuth({ children }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

export default function App() {
  return (
    <Router>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <RequireAuth>
                <AppShell />
              </RequireAuth>
            }
          >
            <Route index element={<PipelineMonitorPage />} />
            <Route path="rules" element={<RuleEngineFlowPage />} />
            <Route path="results" element={<ResultsBrowserPage />} />
            <Route path="integrations" element={<IntegrationsStubPage />} />
          </Route>
        </Routes>
      </AuthProvider>
    </Router>
  );
}
