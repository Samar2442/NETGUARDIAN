const API_BASE = '/api/v1';

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem('netguardian_token');
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> || {}),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let errorDetail = 'API request failed';
    try {
      const errJson = await response.json();
      errorDetail = errJson.detail || errorDetail;
    } catch {
      // ignore
    }
    throw new Error(errorDetail);
  }

  return response.json();
}

export const api = {
  // Auth
  login: (data: any) => request<any>('/auth/login', { method: 'POST', body: JSON.stringify(data) }),
  getMe: () => request<any>('/auth/me'),

  // Monitoring & Health
  getHealthOverview: () => request<any>('/monitoring/overview'),
  getMetricsHistory: (limit = 24) => request<any[]>(`/monitoring/metrics?limit=${limit}`),
  getEvents: (limit = 50) => request<any[]>(`/monitoring/events?limit=${limit}`),
  pollMetrics: () => request<any>('/monitoring/poll', { method: 'POST' }),

  // Devices & Interfaces
  getDevices: () => request<any[]>('/devices'),
  getDevice: (id: string) => request<any>(`/devices/${id}`),
  getInterfaces: () => request<any[]>('/interfaces'),
  toggleInterfaceAdmin: (id: string, status: string) =>
    request<any>(`/interfaces/${id}/admin-status?status=${status}`, { method: 'PUT' }),

  // VLANs & Routing
  getVlans: () => request<any[]>('/vlans'),
  getVlanDepartmentsOverview: () => request<any[]>('/vlans/departments/overview'),
  getVlanDetails: (vlanId: number) => request<any>(`/vlans/${vlanId}`),
  getRoutes: () => request<any[]>('/routes'),

  // Topology
  getTopology: (includeEndpoints = false) =>
    request<any>(`/topology?include_endpoints=${includeEndpoints}`),
  getLinks: () => request<any[]>('/topology/links'),
  getCampusOverview: () => request<any>('/topology/campus-overview'),
  validateTopology: () => request<any>('/topology/validate'),
  resetCampusTopology: () => request<any>('/topology/reset', { method: 'POST' }),

  // Incidents & RCA
  getIncidents: () => request<any[]>('/incidents'),
  getIncident: (id: string) => request<any>(`/incidents/${id}`),
  runDiagnostics: (incidentId: string) =>
    request<any>(`/diagnostics/run?incident_id=${incidentId}`, { method: 'POST' }),
  getEvidence: (incidentId: string) => request<any>(`/diagnostics/${incidentId}/evidence`),

  // Digital Twin Simulator
  runSimulation: (data: any) => request<any>('/simulator/run', { method: 'POST', body: JSON.stringify(data) }),
  getBlastRadius: (type: string, id: string) =>
    request<any>(`/simulator/blast-radius?target_type=${type}&target_id=${id}`),

  // Remediation
  getRemediations: () => request<any[]>('/remediation'),
  approveRemediation: (id: string, approved_by = 'admin') =>
    request<any>(`/remediation/${id}/approve`, { method: 'POST', body: JSON.stringify({ approved_by }) }),
  rejectRemediation: (id: string, rejected_by = 'admin') =>
    request<any>(`/remediation/${id}/reject`, { method: 'POST', body: JSON.stringify({ rejected_by }) }),
  executeRemediation: (id: string, executed_by = 'admin') =>
    request<any>(`/remediation/${id}/execute`, { method: 'POST', body: JSON.stringify({ executed_by }) }),
  rollbackRemediation: (id: string, username = 'admin') =>
    request<any>(`/remediation/${id}/rollback`, { method: 'POST', body: JSON.stringify({ username }) }),

  // CCNA Training Lab
  getTrainingScenarios: () => request<any[]>('/training/scenarios'),
  injectFault: (scenario_key: string, username = 'admin') =>
    request<any>('/training/inject-fault', { method: 'POST', body: JSON.stringify({ scenario_key, username }) }),
  gradeDiagnosis: (expected: string, student: string) =>
    request<any>('/training/grade-diagnosis', {
      method: 'POST',
      body: JSON.stringify({ expected_root_cause: expected, student_diagnosis: student }),
    }),

  // Drift & Audit
  getDeviceDrift: (deviceId: string) => request<any>(`/drift/compare/${deviceId}`),
  getAuditLogs: (limit = 100) => request<any[]>(`/audit?limit=${limit}`),

  // Campus Inventory & Identity
  getCampusInventoryOverview: () => request<any>('/campus/inventory/overview'),
  validateCampusInventory: () => request<any>('/campus/inventory/validate'),
  getCampusStudents: (params: { department?: string; search?: string; limit?: number; offset?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.department) qs.set('department', params.department);
    if (params.search) qs.set('search', params.search);
    qs.set('limit', String(params.limit ?? 25));
    qs.set('offset', String(params.offset ?? 0));
    return request<any[]>(`/campus/students?${qs.toString()}`);
  },
  getStudentNetwork: (studentId: string) => request<any>(`/campus/students/${studentId}/network`),
  getCampusFaculty: (department?: string) =>
    request<any[]>(`/campus/faculty${department ? `?department=${department}` : ''}`),
  getCampusITPersonnel: () => request<any[]>('/campus/it-personnel'),
  getCampusAssignments: (params: { department?: string; limit?: number; offset?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.department) qs.set('department', params.department);
    qs.set('limit', String(params.limit ?? 25));
    qs.set('offset', String(params.offset ?? 0));
    return request<any[]>(`/campus/inventory/assignments?${qs.toString()}`);
  },

  // Telemetry, Events & Fault Simulation (Milestone 4)
  getTelemetryOverview: () => request<any>('/telemetry/overview'),
  getTelemetryDevices: (params: { search?: string; status?: string; limit?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.status) qs.set('status', params.status);
    qs.set('limit', String(params.limit ?? 50));
    return request<any[]>(`/telemetry/devices?${qs.toString()}`);
  },
  getDeviceTelemetryHistory: (deviceId: string, minutes = 60) =>
    request<any>(`/telemetry/devices/${deviceId}/history?minutes=${minutes}`),
  getTelemetryInterfaces: (limit = 50) => request<any[]>(`/telemetry/interfaces?limit=${limit}`),
  getTelemetryVlans: () => request<any[]>('/telemetry/vlans'),
  getTelemetryHealthHistory: (limit = 24) => request<any>(`/telemetry/health?limit=${limit}`),
  collectTelemetryNow: () => request<any>('/telemetry/collect', { method: 'POST' }),
  getFilteredEvents: (params: { severity?: string; search?: string; limit?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.severity) qs.set('severity', params.severity);
    if (params.search) qs.set('search', params.search);
    qs.set('limit', String(params.limit ?? 50));
    return request<any[]>(`/events?${qs.toString()}`);
  },
  acknowledgeEvent: (eventId: string) => request<any>(`/events/${eventId}/acknowledge`, { method: 'POST' }),
  acknowledgeIncident: (incidentId: string) => request<any>(`/incidents/${incidentId}/acknowledge`, { method: 'POST' }),
  resolveIncident: (incidentId: string) => request<any>(`/incidents/${incidentId}/resolve`, { method: 'POST' }),
  getSimulationScenarios: () => request<any[]>('/simulation/scenarios'),
  getSimulationFaults: () => request<any[]>('/simulation/faults'),
  getSimulationStatus: () => request<any>('/simulation/status'),
  injectSimulationFault: (data: any) => request<any>('/simulation/faults', { method: 'POST', body: JSON.stringify(data) }),
  recoverSimulationFault: (faultId: string) => request<any>(`/simulation/faults/${faultId}/recover`, { method: 'POST' }),

  // Incident Lifecycle, Services, SLA & Reporting (Milestone 5)
  assignIncident: (id: string, assigned_to: string, priority?: string) =>
    request<any>(`/incidents/${id}/assign`, { method: 'POST', body: JSON.stringify({ assigned_to, priority }) }),
  transitionIncident: (id: string, target_state: string, reason?: string) =>
    request<any>(`/incidents/${id}/transition`, { method: 'POST', body: JSON.stringify({ target_state, reason }) }),
  addIncidentNote: (id: string, content: string) =>
    request<any>(`/incidents/${id}/notes`, { method: 'POST', body: JSON.stringify({ content }) }),
  getIncidentNotes: (id: string) => request<any[]>(`/incidents/${id}/notes`),
  getIncidentTimeline: (id: string) => request<any[]>(`/incidents/${id}/timeline`),
  getIncidentRelatedEvents: (id: string) => request<any[]>(`/incidents/${id}/related-events`),
  getIncidentEscalations: () => request<any[]>('/incidents/escalations'),
  getServicesSummary: () => request<any>('/services/summary'),
  getCampusServices: () => request<any[]>('/services'),
  getServiceDependencies: (id: string) => request<any[]>(`/services/${id}/dependencies`),
  getSlaOverview: () => request<any>('/sla/overview'),
  getSlaMetrics: () => request<any>('/sla/metrics'),
  getReportJson: (reportType: string) => request<any>(`/reports/${reportType}?format=json`),

  // Milestone 6: Advanced RCA, Predictive Analytics & Intelligent Digital Twin
  getRcaTimeline: (incidentId: string) => request<any>(`/diagnostics/${incidentId}/timeline`),
  getRcaCandidates: (incidentId: string) => request<any>(`/diagnostics/${incidentId}/candidates`),
  getRcaAffectedServices: (incidentId: string) => request<any>(`/diagnostics/${incidentId}/affected-services`),
  getRcaRelatedEvents: (incidentId: string) => request<any>(`/diagnostics/${incidentId}/related-events`),
  getAnalyticsOverview: (hours = 24, horizonMinutes = 60) =>
    request<any>(`/analytics/overview?hours=${hours}&horizon_minutes=${horizonMinutes}`),
  getAnalyticsAnomalies: (hours = 24, limit = 50) =>
    request<any>(`/analytics/anomalies?hours=${hours}&limit=${limit}`),
  getCapacityForecast: (hours = 24, horizonMinutes = 60, limit = 30) =>
    request<any>(`/analytics/capacity-forecast?hours=${hours}&horizon_minutes=${horizonMinutes}&limit=${limit}`),
  getAnalyticsTrends: (entityType = 'device', entityId?: string, hours = 24) => {
    const qs = new URLSearchParams({ entity_type: entityType, hours: String(hours) });
    if (entityId) qs.set('entity_id', entityId);
    return request<any>(`/analytics/trends?${qs.toString()}`);
  },
  getDigitalTwinState: (targetName?: string) =>
    request<any>(targetName ? `/simulator/state?target_name=${encodeURIComponent(targetName)}` : '/simulator/state'),
  compareDigitalTwin: (payload: { scenario_type: string; target_name: string; parameters?: any }) =>
    request<any>('/simulator/compare', { method: 'POST', body: JSON.stringify(payload) }),

  // Milestone 7: Security Operations & Defensive Threat Intelligence
  getSecurityOverview: () => request<any>('/security/overview'),
  getSecurityDetections: (params: {
    severity?: string;
    detection_type?: string;
    device?: string;
    vlan_id?: number;
    department?: string;
    status?: string;
    hours?: number;
    limit?: number;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.severity) qs.set('severity', params.severity);
    if (params.detection_type) qs.set('detection_type', params.detection_type);
    if (params.device) qs.set('device', params.device);
    if (params.vlan_id) qs.set('vlan_id', String(params.vlan_id));
    if (params.department) qs.set('department', params.department);
    if (params.status) qs.set('status', params.status);
    qs.set('hours', String(params.hours ?? 24));
    qs.set('limit', String(params.limit ?? 50));
    return request<any>(`/security/detections?${qs.toString()}`);
  },
  evaluateSecuritySignal: (payload: any) =>
    request<any>('/security/detections/evaluate', { method: 'POST', body: JSON.stringify(payload) }),
  markDetectionFalsePositive: (id: string, reason: string) =>
    request<any>(`/security/detections/${id}/false-positive`, { method: 'POST', body: JSON.stringify({ reason }) }),
  getSecurityRules: () => request<any[]>('/security/rules'),
  getVlanSecurityAssessment: () => request<any>('/security/assessments/vlans'),
  getDeviceSecurityAssessments: (limit = 25) => request<any>(`/security/assessments/devices?limit=${limit}`),
  getAclAssessment: () => request<any>('/security/assessments/acls'),
  getFirewallAssessment: () => request<any>('/security/assessments/firewall'),
  getSecurityIncidents: (limit = 50) => request<any>(`/security/incidents?limit=${limit}`),
  createSecurityIncident: (payload: any) =>
    request<any>('/security/incidents', { method: 'POST', body: JSON.stringify(payload) }),
  getSecurityIncidentEvidence: (incidentId: string) => request<any[]>(`/security/incidents/${incidentId}/evidence`),
  addSecurityIncidentEvidence: (incidentId: string, payload: any) =>
    request<any>(`/security/incidents/${incidentId}/evidence`, { method: 'POST', body: JSON.stringify(payload) }),
  getSecurityIncidentRecommendations: (incidentId: string) =>
    request<any>(`/security/incidents/${incidentId}/recommendations`),

  // Milestone 8: Real Device Integration, Telemetry & Virtual Labs
  getIntegrationProfiles: (environment?: string) =>
    request<any>(environment ? `/integrations/profiles?environment=${encodeURIComponent(environment)}` : '/integrations/profiles'),
  testIntegrationProfile: (profileId: string) =>
    request<any>(`/integrations/profiles/${profileId}/test`, { method: 'POST' }),
  discoverProfileCapabilities: (profileId: string) =>
    request<any>(`/integrations/profiles/${profileId}/capabilities`, { method: 'POST' }),
  getRealTelemetryHealth: () => request<any>('/integrations/telemetry/health'),
  pollRealTelemetry: (profileId: string) =>
    request<any>(`/integrations/telemetry/poll/${profileId}`, { method: 'POST' }),
  getSyslogEvents: (limit = 30) => request<any[]>(`/integrations/syslog/events?limit=${limit}`),
  getLabServers: () => request<any[]>('/integrations/labs/servers'),
  discoverLabServer: (serverId: string) =>
    request<any>(`/integrations/labs/servers/${serverId}/discover`, { method: 'POST' }),
  syncLabServer: (serverId: string, targetId: string) =>
    request<any>(`/integrations/labs/servers/${serverId}/sync`, { method: 'POST', body: JSON.stringify({ target_id: targetId }) }),
  getIntegrationValidationReport: () => request<any>('/integrations/validation-report'),

  // Milestone 9: Configuration Backup, Compliance, Drift & Change Management
  createConfigBackup: (payload: { device_id: string; environment?: string; config_type?: string; mark_as_baseline?: boolean }) =>
    request<any>('/config/backups', { method: 'POST', body: JSON.stringify(payload) }),
  getDeviceBackups: (deviceId: string, environment?: string) =>
    request<any[]>(`/config/backups/${deviceId}${environment ? `?environment=${encodeURIComponent(environment)}` : ''}`),
  getConfigVersionDetail: (snapshotId: string) => request<any>(`/config/versions/${snapshotId}`),
  compareConfigVersions: (snapshot_a_id: string, snapshot_b_id: string) =>
    request<any>('/config/compare', { method: 'POST', body: JSON.stringify({ snapshot_a_id, snapshot_b_id }) }),
  prepareRestorePreview: (device_id: string, target_snapshot_id: string) =>
    request<any>('/config/restore-preview', { method: 'POST', body: JSON.stringify({ device_id, target_snapshot_id }) }),
  evaluateDeviceCompliance: (deviceId: string, environment = 'SIMULATION') =>
    request<any>(`/config/compliance/evaluate/${deviceId}?environment=${encodeURIComponent(environment)}`, { method: 'POST' }),
  evaluateCampusCompliance: (environment = 'SIMULATION') =>
    request<any>(`/config/compliance/evaluate-all?environment=${encodeURIComponent(environment)}`, { method: 'POST' }),
  getComplianceOverview: (environment?: string) =>
    request<any>(`/config/compliance/overview${environment ? `?environment=${encodeURIComponent(environment)}` : ''}`),
  getComplianceResults: (params: { environment?: string; device_id?: string; severity?: string; status?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.environment) qs.set('environment', params.environment);
    if (params.device_id) qs.set('device_id', params.device_id);
    if (params.severity) qs.set('severity', params.severity);
    if (params.status) qs.set('status', params.status);
    return request<any[]>(`/config/compliance/results?${qs.toString()}`);
  },
  detectConfigDrift: (deviceId: string, environment = 'SIMULATION') =>
    request<any>(`/config/drift/detect/${deviceId}?environment=${encodeURIComponent(environment)}`, { method: 'POST' }),
  getDriftHistory: (environment?: string) =>
    request<any[]>(`/config/drift/history${environment ? `?environment=${encodeURIComponent(environment)}` : ''}`),

  getChangesOverview: () => request<any>('/changes/overview'),
  getChanges: (params: { state?: string; environment?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.state) qs.set('state', params.state);
    if (params.environment) qs.set('environment', params.environment);
    return request<any[]>(`/changes?${qs.toString()}`);
  },
  createChange: (payload: any) => request<any>('/changes', { method: 'POST', body: JSON.stringify(payload) }),
  submitChange: (id: string) => request<any>(`/changes/${id}/submit`, { method: 'POST' }),
  approveChange: (id: string) => request<any>(`/changes/${id}/approve`, { method: 'POST' }),
  rejectChange: (id: string, reason: string) =>
    request<any>(`/changes/${id}/reject`, { method: 'POST', body: JSON.stringify({ reason }) }),
  precheckChange: (id: string) => request<any>(`/changes/${id}/precheck`, { method: 'POST' }),
  executeChange: (id: string) => request<any>(`/changes/${id}/execute`, { method: 'POST' }),
  verifyChange: (id: string) => request<any>(`/changes/${id}/verify`, { method: 'POST' }),
  rollbackChange: (id: string) => request<any>(`/changes/${id}/rollback`, { method: 'POST' }),
  getChangeTimeline: (id: string) => request<any[]>(`/changes/${id}/timeline`),

  // Advanced Enterprise Topology & Animated Scenarios
  getEnterpriseTopology: () => request<any>('/enterprise/topology'),
  getEnterpriseVlansIpPlan: () => request<any>('/enterprise/vlans-ip-plan'),
  validateEnterpriseTopology: () => request<any>('/enterprise/validate'),
  traceEnterprisePath: (source_id: string, target_id: string) =>
    request<any>(`/enterprise/path-trace?source_id=${encodeURIComponent(source_id)}&target_id=${encodeURIComponent(target_id)}`),
  getScenarios: () => request<any[]>('/enterprise/scenarios'),
  runScenario: (scenarioKey: string, seed = 42) =>
    request<any>(`/enterprise/scenarios/${encodeURIComponent(scenarioKey)}/run?seed=${seed}`, { method: 'POST' }),

  // Milestone 10: Performance Analytics, Security Intelligence & Executive Reporting
  getHistoricalPerformance: (params: { environment?: string; scope_type?: string; scope_id?: string; hours?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.environment) qs.set('environment', params.environment);
    if (params.scope_type) qs.set('scope_type', params.scope_type);
    if (params.scope_id) qs.set('scope_id', params.scope_id);
    qs.set('hours', String(params.hours ?? 24));
    return request<any>(`/analytics/performance/historical?${qs.toString()}`);
  },
  getNetworkBottlenecks: (environment = 'SIMULATION', hours = 24) =>
    request<any>(`/analytics/performance/bottlenecks?environment=${encodeURIComponent(environment)}&hours=${hours}`),
  getCapacityPlanning: (environment = 'SIMULATION', hours = 24, horizonMinutes = 120) =>
    request<any>(`/analytics/performance/capacity-planning?environment=${encodeURIComponent(environment)}&hours=${hours}&horizon_minutes=${horizonMinutes}`),
  getSecurityAnalyticsSummary: (environment = 'SIMULATION', hours = 24) =>
    request<any>(`/analytics/security/summary?environment=${encodeURIComponent(environment)}&hours=${hours}`),
  getIncidentIntelligence: (environment = 'SIMULATION', hours = 168) =>
    request<any>(`/analytics/incidents/intelligence?environment=${encodeURIComponent(environment)}&hours=${hours}`),
  getRiskAssessment: (environment = 'SIMULATION') =>
    request<any>(`/analytics/risk/assessment?environment=${encodeURIComponent(environment)}`),
  getCorrelationInsights: (environment = 'SIMULATION', hours = 24) =>
    request<any>(`/analytics/correlation/insights?environment=${encodeURIComponent(environment)}&hours=${hours}`),

  getExecutiveDashboard: (environment = 'SIMULATION') =>
    request<any>(`/reports/executive/dashboard?environment=${encodeURIComponent(environment)}`),
  getReportCatalog: () => request<any[]>('/reports/catalog'),
  getReportHistory: (environment = 'SIMULATION') =>
    request<any[]>(`/reports/history?environment=${encodeURIComponent(environment)}`),
  getReportSchedules: () => request<any[]>('/reports/schedules'),
  createReportSchedule: (payload: any) =>
    request<any>('/reports/schedules', { method: 'POST', body: JSON.stringify(payload) }),
  runReportSchedule: (scheduleId: string) =>
    request<any>(`/reports/schedules/${scheduleId}/run`, { method: 'POST' }),
  generateReportJson: (payload: { report_type: string; environment: string; hours: number; export_format: string }) =>
    request<any>('/reports/generate', { method: 'POST', body: JSON.stringify(payload) }),

  // Milestone 14: AI NOC Intelligence & Assistant
  askAiAssistant: (payload: { question: string; incident_id?: string; device_id?: string }) =>
    request<any>('/ai/assistant/ask', { method: 'POST', body: JSON.stringify(payload) }),
  getAiTools: () => request<any>('/ai/tools'),
  getAiAnomalies: (hours = 24) => request<any>(`/ai/anomalies?hours=${hours}`),
  getAiIncidentAnalysis: (incidentId: string) => request<any>(`/ai/incidents/${incidentId}/analysis`),
  getAiInvestigations: (limit = 20) => request<any[]>(`/ai/investigations?limit=${limit}`),

  // Milestone 15: Predictive Operations, Capacity & Self-Healing
  getPredictiveFailures: (hours = 24, horizonMinutes = 120) =>
    request<any>(`/predictive/failures?hours=${hours}&horizon_minutes=${horizonMinutes}`),
  getPredictionAccuracy: () => request<any>('/predictive/accuracy'),
  getCapacityAnalysis: (forecastDays = 30, environment = 'SIMULATION') =>
    request<any>(`/capacity/analysis?forecast_days=${forecastDays}&environment=${encodeURIComponent(environment)}`),
  getSelfHealingPolicies: () => request<any[]>('/self-healing/policies'),
  toggleSelfHealingPolicy: (policyKey: string, enabled: boolean) =>
    request<any>(`/self-healing/policies/${encodeURIComponent(policyKey)}/toggle`, {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    }),
  getAutomationControl: () => request<any>('/self-healing/control'),
  updateAutomationControl: (action: string) =>
    request<any>('/self-healing/control', { method: 'POST', body: JSON.stringify({ action }) }),
  getSelfHealingExecutions: (limit = 25) => request<any[]>(`/self-healing/executions?limit=${limit}`),
};
