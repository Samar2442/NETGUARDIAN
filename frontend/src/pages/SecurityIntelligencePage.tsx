import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { StatCard } from '../components/common/StatCard';
import { Badge } from '../components/common/Badge';
import { Network3DCard } from '../components/3d/Network3DCard';
import { ShieldAlert, ShieldCheck, Clock, AlertTriangle, GitMerge } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts';

export const SecurityIntelligencePage: React.FC = () => {
  const [env, setEnv] = useState('SIMULATION');
  const [hours, setHours] = useState(24);
  const [secSummary, setSecSummary] = useState<any | null>(null);
  const [incIntel, setIncIntel] = useState<any | null>(null);
  const [risk, setRisk] = useState<any | null>(null);
  const [corr, setCorr] = useState<any | null>(null);
  const [devices, setDevices] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([
      api.getSecurityAnalyticsSummary(env, hours).catch(() => null),
      api.getIncidentIntelligence(env, Math.max(hours, 168)).catch(() => null),
      api.getRiskAssessment(env).catch(() => null),
      api.getCorrelationInsights(env, hours).catch(() => null),
      api.getDevices().catch(() => []),
    ]).then(([s, ii, rk, cr, devs]) => {
      setSecSummary(s);
      setIncIntel(ii);
      setRisk(rk);
      setCorr(cr);
      setDevices(devs || []);
    });
  }, [env, hours]);

  const sevChartData = Object.entries(secSummary?.severity_distribution || {}).map(([k, v]) => ({
    severity: k,
    count: v,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div>
          <div className="flex items-center space-x-3">
            <ShieldAlert className="w-5 h-5 text-cyan-600 dark:text-cyan-400" />
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">Security &amp; Incident Intelligence Center</h1>
            <Badge variant="info">{env}</Badge>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Detection trends, MTTD/MTTA/MTTR incident analytics, evidence-based heuristic risk, and cross-domain correlation.
          </p>
        </div>

        <div className="flex items-center gap-2 font-mono text-xs">
          <select value={env} onChange={(e) => setEnv(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-700 dark:text-slate-200">
            <option value="SIMULATION">SIMULATION</option>
            <option value="LAB">LAB</option>
            <option value="PRODUCTION">PRODUCTION</option>
          </select>
          <select value={hours} onChange={(e) => setHours(Number(e.target.value))} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-700 dark:text-slate-200">
            <option value={1}>Last 1h</option>
            <option value={6}>Last 6h</option>
            <option value={24}>Last 24h</option>
            <option value={168}>Last 7d</option>
            <option value={720}>Last 30d</option>
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard title="Detected Events" value={secSummary?.detected_events_count ?? 0} subtitle={`Confirmed Sec Incidents: ${secSummary?.confirmed_security_incidents_count ?? 0}`} icon={ShieldAlert} color="amber" />
        <StatCard title="MTTR / MTTA" value={incIntel?.mttr_minutes != null ? `${incIntel.mttr_minutes}m` : 'N/A'} subtitle={`MTTA: ${incIntel?.mtta_minutes != null ? `${incIntel.mtta_minutes}m` : 'N/A'} | MTTD: ${incIntel?.mttd_minutes ?? 'N/A'}m`} icon={Clock} color="cyan" />
        <StatCard title="Resolution Rate" value={incIntel?.resolution_success_rate_pct != null ? `${incIntel.resolution_success_rate_pct}%` : 'N/A'} subtitle={`Total Incidents: ${incIntel?.total_incidents ?? 0}`} icon={ShieldCheck} color="emerald" />
        <StatCard title="Assessed Risks" value={risk?.total_risks ?? 0} subtitle={risk?.status || 'UNKNOWN'} icon={AlertTriangle} color="rose" />
      </div>

      <Network3DCard
        title="3D Affected Asset Risk Visualization"
        subtitle="Highlights assets associated with security detections or incidents"
        nodes={devices}
        mode="security"
        heightClass="h-56"
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
          <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold mb-4">Detection Severity Distribution</h2>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sevChartData.length ? sevChartData : [{ severity: 'NONE', count: 0 }]}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" className="dark:stroke-slate-800" />
                <XAxis dataKey="severity" stroke="#94a3b8" fontSize={11} />
                <YAxis stroke="#94a3b8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', fontSize: 11 }} />
                <Bar dataKey="count" fill="#06b6d4" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">Evidence-Based Risk Assessment</h2>
            <Badge variant={risk?.status === 'INSUFFICIENT_DATA' ? 'warning' : 'info'}>{risk?.status || 'UNKNOWN'}</Badge>
          </div>
          <p className="text-[11px] font-mono text-slate-500 dark:text-slate-400">{risk?.disclaimer}</p>
          <div className="space-y-2 max-h-44 overflow-y-auto text-xs font-mono">
            {(risk?.risks || []).map((r: any, idx: number) => (
              <div key={idx} className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                <div className="flex justify-between">
                  <span className="font-bold text-slate-900 dark:text-white">{r.category}</span>
                  <Badge variant={r.severity === 'CRITICAL' ? 'danger' : 'warning'}>{r.severity}</Badge>
                </div>
                <div className="text-slate-600 dark:text-slate-300 mt-1">{r.evidence}</div>
              </div>
            ))}
            {(!risk?.risks || risk.risks.length === 0) && (
              <div className="text-slate-500 dark:text-slate-400">No elevated risk findings recorded for {env}.</div>
            )}
          </div>
        </div>
      </div>

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div className="flex items-center gap-2 mb-3">
          <GitMerge className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">Cross-Domain Correlation Insights (Not Causation)</h2>
        </div>
        <div className="space-y-2 text-xs font-mono">
          {(corr?.insights || []).map((ins: any, idx: number) => (
            <div key={idx} className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
              <div className="font-bold text-cyan-600 dark:text-cyan-400">{ins.title}</div>
              <div className="text-slate-700 dark:text-slate-300 mt-0.5">{ins.evidence}</div>
              <div className="text-[10px] text-slate-400 mt-0.5">{ins.note}</div>
            </div>
          ))}
          {(!corr?.insights || corr.insights.length === 0) && (
            <div className="text-slate-500 dark:text-slate-400">No cross-domain correlations detected in the selected window.</div>
          )}
        </div>
      </div>
    </div>
  );
};
