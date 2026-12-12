import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { HealthOverview, Incident } from '../types';
import { StatCard } from '../components/common/StatCard';
import { Badge } from '../components/common/Badge';
import { Network3DCard } from '../components/3d/Network3DCard';
import { Link } from 'react-router-dom';
import {
  Server,
  AlertTriangle,
  Activity,
  ShieldCheck,
  ShieldAlert,
  Zap,
  ArrowRight,
  Layers,
  CheckCircle2,
  Bot,
  Plug,
  Wrench,
  Gauge,
} from 'lucide-react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts';

export const OverviewDashboard: React.FC = () => {
  const [health, setHealth] = useState<HealthOverview | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [metricsHistory, setMetricsHistory] = useState<any[]>([]);
  const [devices, setDevices] = useState<any[]>([]);
  const [links, setLinks] = useState<any[]>([]);
  const [vlans, setVlans] = useState<any[]>([]);
  const [servicesSummary, setServicesSummary] = useState<any | null>(null);
  const [slaOverview, setSlaOverview] = useState<any | null>(null);
  const [securitySummary, setSecuritySummary] = useState<any | null>(null);
  const [predictive, setPredictive] = useState<any | null>(null);
  const [remediations, setRemediations] = useState<any[]>([]);
  const [integrationReport, setIntegrationReport] = useState<any | null>(null);
  const [automationCtrl, setAutomationCtrl] = useState<any | null>(null);

  const [envFilter, setEnvFilter] = useState<string>('ALL');
  const [deptFilter, setDeptFilter] = useState<string>('ALL');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setError(null);
      const [h, incs, hist, devs, lks, vls, svc, sla, sec, pred, rems, integ, auto] = await Promise.all([
        api.getHealthOverview(),
        api.getIncidents(),
        api.getMetricsHistory(15),
        api.getDevices().catch(() => []),
        api.getLinks().catch(() => []),
        api.getVlans().catch(() => []),
        api.getServicesSummary().catch(() => null),
        api.getSlaOverview().catch(() => null),
        api.getSecurityAnalyticsSummary('SIMULATION', 24).catch(() => null),
        api.getPredictiveFailures(24, 120).catch(() => null),
        api.getRemediations().catch(() => []),
        api.getIntegrationValidationReport().catch(() => null),
        api.getAutomationControl().catch(() => null),
      ]);
      setHealth(h);
      setIncidents(incs || []);
      setMetricsHistory(hist || []);
      setDevices(devs || []);
      setLinks(lks || []);
      setVlans(vls || []);
      setServicesSummary(svc);
      setSlaOverview(sla);
      setSecuritySummary(sec);
      setPredictive(pred);
      setRemediations(rems || []);
      setIntegrationReport(integ);
      setAutomationCtrl(auto);
    } catch (e: any) {
      setError(e?.message || 'Unable to load NOC telemetry.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 10000);
    return () => clearInterval(interval);
  }, []);

  const filteredDevices = devices.filter((d) => {
    const envOk = envFilter === 'ALL' || (d.environment || 'SIMULATION').toUpperCase() === envFilter;
    const deptOk = deptFilter === 'ALL' || (d.department || '').toUpperCase() === deptFilter;
    return envOk && deptOk;
  });

  const onlineDevices = filteredDevices.filter((d) => d.status === 'online' || d.status === 'up').length;
  const activeIncidents = incidents.filter((i) => !['RESOLVED', 'CLOSED'].includes((i.status || '').toUpperCase()));
  const pendingApprovals = remediations.filter((r) => r.status === 'PENDING_APPROVAL');
  const criticalSec = securitySummary?.severity_distribution?.CRITICAL ?? 0;
  const predCount = predictive?.count ?? predictive?.predictions?.length ?? 0;

  return (
    <div className="space-y-6">
      {/* Top Banner & Filters */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">Enterprise NOC Dashboard</h1>
            <Badge variant="info">SOURCE: {envFilter === 'ALL' ? 'SIMULATION / LAB' : envFilter}</Badge>
            <Badge variant={automationCtrl?.emergency_stopped ? 'danger' : automationCtrl?.global_paused ? 'warning' : 'success'}>
              AUTOMATION: {automationCtrl?.emergency_stopped ? 'STOPPED' : automationCtrl?.global_paused ? 'PAUSED' : 'CONTROLLED'}
            </Badge>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Unified infrastructure health, incidents, security intelligence, predictive warnings, and approval-gated operations.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
          <select
            aria-label="Environment filter"
            value={envFilter}
            onChange={(e) => setEnvFilter(e.target.value)}
            className="px-2.5 py-1.5 rounded border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-800 dark:text-slate-200"
          >
            <option value="ALL">Env: ALL</option>
            <option value="SIMULATION">Env: SIMULATION</option>
            <option value="LAB">Env: LAB</option>
            <option value="PRODUCTION">Env: PRODUCTION</option>
          </select>
          <select
            aria-label="Department filter"
            value={deptFilter}
            onChange={(e) => setDeptFilter(e.target.value)}
            className="px-2.5 py-1.5 rounded border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-800 dark:text-slate-200"
          >
            <option value="ALL">Dept: ALL</option>
            <option value="CSE">Dept: CSE</option>
            <option value="IT">Dept: IT</option>
            <option value="ECE">Dept: ECE</option>
          </select>
          <Link
            to="/ai-assistant"
            className="px-3 py-1.5 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 rounded flex items-center gap-1.5"
          >
            <Bot className="w-3.5 h-3.5 text-cyan-500" />
            <span>AI Copilot</span>
          </Link>
          <Link
            to="/remediation"
            className="px-3 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-white rounded flex items-center gap-1.5"
          >
            <span>Remediation</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded bg-rose-950/30 border border-rose-700/50 text-xs font-mono text-rose-400">
          Error loading NOC data: {error}
        </div>
      )}

      {/* Primary KPI Grid (Pillars 1-5) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard
          title="Overall Network Health"
          value={health ? `${health.overall_health}%` : 'N/A'}
          subtitle={health ? `Avail: ${health.availability}% | Config: ${health.configuration}%` : loading ? 'Loading...' : 'Unavailable'}
          icon={Activity}
          color={(health?.overall_health ?? 0) > 85 ? 'emerald' : 'amber'}
        />
        <StatCard
          title="Device Availability"
          value={`${onlineDevices} / ${filteredDevices.length}`}
          subtitle={`${Math.max(0, filteredDevices.length - onlineDevices)} Non-Online`}
          icon={Server}
          color="cyan"
        />
        <StatCard
          title="Active Incidents"
          value={activeIncidents.length}
          subtitle={`${health?.critical_alerts ?? 0} Critical / High`}
          icon={AlertTriangle}
          color={activeIncidents.length > 0 ? 'rose' : 'emerald'}
        />
        <StatCard
          title="Critical Security"
          value={criticalSec}
          subtitle={`Total Detections (24h): ${securitySummary?.total_detections ?? 0}`}
          icon={ShieldAlert}
          color={criticalSec > 0 ? 'rose' : 'indigo'}
        />
        <StatCard
          title="Network Performance"
          value={health ? `${health.avg_latency_ms} ms` : 'N/A'}
          subtitle={health ? `Packet Loss: ${health.avg_packet_loss_pct}%` : 'No telemetry'}
          icon={Zap}
          color="indigo"
        />
      </div>

      {/* Secondary NOC Operations Grid (Pillars 6-12) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-4">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500 flex items-center gap-1.5">
            <Layers className="w-3.5 h-3.5 text-cyan-500" /> VLAN Health
          </div>
          <div className="text-lg font-bold text-slate-900 dark:text-white mt-1">{vlans.length} VLANs</div>
          <div className="text-[11px] font-mono text-slate-500">
            Active: {vlans.filter((v) => v.status === 'active').length}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500 flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-500" /> Service Availability
          </div>
          <div className="text-lg font-bold text-slate-900 dark:text-white mt-1">
            {servicesSummary ? `${servicesSummary.operational ?? 0} / ${servicesSummary.total_services ?? 0}` : 'N/A'}
          </div>
          <div className="text-[11px] font-mono text-slate-500">Operational Services</div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500 flex items-center gap-1.5">
            <Gauge className="w-3.5 h-3.5 text-indigo-500" /> SLA Status
          </div>
          <div className="text-lg font-bold text-slate-900 dark:text-white mt-1">
            {slaOverview?.compliant_count != null ? `${slaOverview.compliant_count} Compliant` : 'N/A'}
          </div>
          <div className="text-[11px] font-mono text-slate-500">
            Breaches: {slaOverview?.breached_count ?? 0}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500 flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5 text-amber-500" /> Predictive Warnings
          </div>
          <div className="text-lg font-bold text-slate-900 dark:text-white mt-1">{predCount}</div>
          <div className="text-[11px] font-mono text-slate-500">
            Status: {predictive?.status || 'INSUFFICIENT_DATA'}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500 flex items-center gap-1.5">
            <Wrench className="w-3.5 h-3.5 text-cyan-500" /> Pending Approvals
          </div>
          <div className="text-lg font-bold text-slate-900 dark:text-white mt-1">{pendingApprovals.length}</div>
          <div className="text-[11px] font-mono text-slate-500">Human Approval Required</div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
          <div className="text-[11px] font-mono uppercase text-slate-500 flex items-center gap-1.5">
            <Plug className="w-3.5 h-3.5 text-slate-400" /> Integration Health
          </div>
          <div className="text-lg font-bold text-slate-900 dark:text-white mt-1">
            {integrationReport?.integrations?.CISCO_SSH?.status || 'NOT_CONFIGURED'}
          </div>
          <div className="text-[11px] font-mono text-slate-500">
            Breaker: {automationCtrl?.circuit_breaker_open ? 'OPEN' : 'CLOSED'}
          </div>
        </div>
      </div>

      {/* Historical Performance Chart & Formula Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Historical Health &amp; Performance Trend</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">Database-backed polling history (SIMULATION)</p>
            </div>
            <Badge variant="info">SIMULATED TELEMETRY</Badge>
          </div>
          {metricsHistory.length === 0 ? (
            <div className="h-60 flex items-center justify-center text-xs font-mono text-slate-500">
              {loading ? 'Loading telemetry history...' : 'INSUFFICIENT_DATA: No historical health metrics recorded yet.'}
            </div>
          ) : (
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={metricsHistory}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" className="dark:stroke-slate-800" />
                  <XAxis dataKey="timestamp" stroke="#94a3b8" tick={false} />
                  <YAxis domain={[0, 100]} stroke="#94a3b8" textAnchor="end" />
                  <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155' }} />
                  <Line type="monotone" dataKey="overall_health" stroke="#10b981" strokeWidth={2} name="Health Score (%)" dot={false} />
                  <Line type="monotone" dataKey="risk_score" stroke="#ef4444" strokeWidth={2} name="Risk Index" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center space-x-2 mb-2">
              <ShieldCheck className="w-5 h-5 text-cyan-500 dark:text-cyan-400" />
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Health Formula Breakdown</h2>
            </div>
            <div className="space-y-3 font-mono text-xs mt-4">
              {[
                { label: 'Availability (30%)', value: health?.availability ?? 0, color: 'bg-emerald-500' },
                { label: 'Performance (20%)', value: health?.performance ?? 0, color: 'bg-cyan-500' },
                { label: 'Configuration (20%)', value: health?.configuration ?? 0, color: 'bg-blue-500' },
                { label: 'Security (15%)', value: health?.security ?? 0, color: 'bg-indigo-500' },
                { label: 'Redundancy (15%)', value: health?.redundancy ?? 0, color: 'bg-amber-500' },
              ].map((item) => (
                <div key={item.label}>
                  <div className="flex justify-between text-slate-700 dark:text-slate-300 mb-1">
                    <span>{item.label}</span>
                    <span>{health ? `${item.value}%` : 'N/A'}</span>
                  </div>
                  <div className="w-full bg-slate-100 dark:bg-slate-950 rounded-full h-1.5">
                    <div className={`${item.color} h-1.5 rounded-full`} style={{ width: `${item.value}%` }} />
                  </div>
                </div>
              ))}
            </div>
          </div>
          <div className="mt-4 p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-[11px] font-mono text-slate-500 dark:text-slate-400">
            Health = (Avail × 0.3) + (Perf × 0.2) + (Config × 0.2) + (Sec × 0.15) + (Redun × 0.15)
          </div>
        </div>
      </div>

      {/* 3D Campus Health Overview */}
      <Network3DCard
        title="Campus Network 3D Health Map"
        subtitle="3-tier topology colored by operational status (SIMULATION)"
        nodes={filteredDevices}
        links={links}
        mode="health"
        heightClass="h-64"
      />

      {/* Active Incidents Table */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center space-x-2">
            <AlertTriangle className="w-4 h-4 text-amber-500 dark:text-amber-400" />
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Active Incidents</h2>
          </div>
          <Link to="/incidents" className="text-xs text-cyan-600 dark:text-cyan-400 hover:underline font-mono">
            View All Incidents →
          </Link>
        </div>

        {activeIncidents.length === 0 ? (
          <div className="p-8 text-center text-slate-500 dark:text-slate-400 font-mono text-xs">
            <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto mb-2 opacity-80" />
            No active incidents detected.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-50 dark:bg-slate-950/80 text-slate-500 dark:text-slate-400 uppercase text-[10px] tracking-wider border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="p-3">Incident ID</th>
                  <th className="p-3">Title</th>
                  <th className="p-3">Severity</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Source Device</th>
                  <th className="p-3">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {activeIncidents.slice(0, 5).map((inc) => (
                  <tr key={inc.id}>
                    <td className="p-3 text-cyan-600 dark:text-cyan-400 font-bold">{inc.incident_number}</td>
                    <td className="p-3 text-slate-800 dark:text-slate-200">{inc.title}</td>
                    <td className="p-3">
                      <Badge variant={inc.severity === 'critical' || inc.severity === 'high' ? 'danger' : 'warning'}>
                        {inc.severity.toUpperCase()}
                      </Badge>
                    </td>
                    <td className="p-3">
                      <Badge variant="purple">{inc.status}</Badge>
                    </td>
                    <td className="p-3 text-slate-700 dark:text-slate-300">{inc.source_device_name || 'N/A'}</td>
                    <td className="p-3">
                      <Link
                        to={`/diagnostics?incident=${inc.id}`}
                        className="px-2.5 py-1 bg-cyan-50 dark:bg-cyan-950 text-cyan-600 dark:text-cyan-300 border border-cyan-200 dark:border-cyan-800 rounded text-[11px]"
                      >
                        Inspect RCA →
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
