import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useAppStore } from './store/useAppStore';

import { MainLayout } from './components/layout/MainLayout';
import { LoginPage } from './pages/LoginPage';
import { LandingPage } from './pages/LandingPage';
import { OverviewDashboard } from './pages/OverviewDashboard';
import { TopologyPage } from './pages/TopologyPage';
import { DevicesPage } from './pages/DevicesPage';
import { InterfacesPage } from './pages/InterfacesPage';
import { VlanPage } from './pages/VlanPage';
import { RoutingPage } from './pages/RoutingPage';
import { MonitoringPage } from './pages/MonitoringPage';
import { IncidentsPage } from './pages/IncidentsPage';
import { RcaPage } from './pages/RcaPage';
import { DigitalTwinPage } from './pages/DigitalTwinPage';
import { RemediationPage } from './pages/RemediationPage';
import { TrainingLabPage } from './pages/TrainingLabPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { AuditLogsPage } from './pages/AuditLogsPage';
import { SettingsPage } from './pages/SettingsPage';
import { CampusInventoryPage } from './pages/CampusInventoryPage';
import { FaultSimulationPage } from './pages/FaultSimulationPage';
import { ServicesSlaPage } from './pages/ServicesSlaPage';
import { SecurityOperationsPage } from './pages/SecurityOperationsPage';
import { NetworkIntegrationPage } from './pages/NetworkIntegrationPage';
import { CompliancePage } from './pages/CompliancePage';
import { ChangeManagementPage } from './pages/ChangeManagementPage';
import { EnterpriseArchitecturePage } from './pages/EnterpriseArchitecturePage';
import { ScenarioCenterPage } from './pages/ScenarioCenterPage';
import { SecurityIntelligencePage } from './pages/SecurityIntelligencePage';
import { ExecutiveReportingPage } from './pages/ExecutiveReportingPage';
import { AINocAssistantPage } from './pages/AINocAssistantPage';
import { PredictiveOperationsPage } from './pages/PredictiveOperationsPage';

// Protected route: redirect to landing if not authenticated
const PrivateRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated } = useAppStore();
  if (!isAuthenticated) return <Navigate to="/landing" replace />;
  return <>{children}</>;
};

export const App: React.FC = () => {
  const { setWsConnected, isAuthenticated, token } = useAppStore();

  useEffect(() => {
    if (!isAuthenticated || !token) {
      setWsConnected(false);
      return;
    }

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws?token=${encodeURIComponent(token)}`;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let cancelled = false;
    let attempt = 0;

    const connect = () => {
      if (cancelled) return;
      try {
        ws = new WebSocket(wsUrl);
        ws.onopen = () => {
          attempt = 0;
          setWsConnected(true);
        };
        ws.onclose = () => {
          setWsConnected(false);
          if (!cancelled) {
            const delay = Math.min(30000, 1000 * Math.pow(2, attempt));
            attempt += 1;
            reconnectTimer = window.setTimeout(connect, delay);
          }
        };
        ws.onerror = () => setWsConnected(false);
      } catch {
        setWsConnected(false);
      }
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [setWsConnected, isAuthenticated, token]);

  return (
    <BrowserRouter>
      <Routes>
        {/* Public routes */}
        <Route path="/landing" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />

        {/* Root: authenticated → dashboard, unauthenticated → landing */}
        <Route
          path="/"
          element={
            isAuthenticated
              ? <MainLayout />
              : <Navigate to="/landing" replace />
          }
        >
          <Route index element={<OverviewDashboard />} />
          <Route path="topology" element={<TopologyPage />} />
          <Route path="campus-inventory" element={<CampusInventoryPage />} />
          <Route path="devices" element={<DevicesPage />} />
          <Route path="interfaces" element={<InterfacesPage />} />
          <Route path="vlans" element={<VlanPage />} />
          <Route path="routing" element={<RoutingPage />} />
          <Route path="monitoring" element={<MonitoringPage />} />
          <Route path="fault-simulation" element={<FaultSimulationPage />} />
          <Route path="incidents" element={<IncidentsPage />} />
          <Route path="services" element={<ServicesSlaPage />} />
          <Route path="security" element={<SecurityOperationsPage />} />
          <Route path="integrations" element={<NetworkIntegrationPage />} />
          <Route path="diagnostics" element={<RcaPage />} />
          <Route path="simulator" element={<DigitalTwinPage />} />
          <Route path="remediation" element={<RemediationPage />} />
          <Route path="compliance" element={<CompliancePage />} />
          <Route path="changes" element={<ChangeManagementPage />} />
          <Route path="enterprise" element={<EnterpriseArchitecturePage />} />
          <Route path="scenarios" element={<ScenarioCenterPage />} />
          <Route path="training" element={<TrainingLabPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="security-intel" element={<SecurityIntelligencePage />} />
          <Route path="executive-reports" element={<ExecutiveReportingPage />} />
          <Route path="ai-assistant" element={<AINocAssistantPage />} />
          <Route path="predictive-ops" element={<PredictiveOperationsPage />} />
          <Route path="audit" element={<AuditLogsPage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
};
