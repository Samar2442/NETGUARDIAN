import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { StatCard } from '../components/common/StatCard';
import { Badge } from '../components/common/Badge';
import { useAppStore } from '../store/useAppStore';
import { FileBarChart, Download, Calendar, Play, CheckCircle2, ShieldCheck, Server, AlertOctagon } from 'lucide-react';

export const ExecutiveReportingPage: React.FC = () => {
  const { role } = useAppStore();
  const [env, setEnv] = useState('SIMULATION');
  const [dash, setDash] = useState<any | null>(null);
  const [catalog, setCatalog] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [schedules, setSchedules] = useState<any[]>([]);
  const [selectedType, setSelectedType] = useState('executive_summary');
  const [hours, setHours] = useState(24);
  const [preview, setPreview] = useState<any | null>(null);
  const [schedName, setSchedName] = useState('Daily Executive Summary');
  const [schedFreq, setSchedFreq] = useState('DAILY');
  const [msg, setMsg] = useState<string | null>(null);

  const loadAll = async () => {
    const [d, cat, hist, sch] = await Promise.all([
      api.getExecutiveDashboard(env).catch(() => null),
      api.getReportCatalog().catch(() => []),
      api.getReportHistory(env).catch(() => []),
      api.getReportSchedules().catch(() => []),
    ]);
    setDash(d);
    setCatalog(cat || []);
    setHistory(hist || []);
    setSchedules(sch || []);
  };

  useEffect(() => {
    loadAll();
  }, [env]);

  const handleGeneratePreview = async () => {
    setMsg(null);
    try {
      const res = await api.generateReportJson({
        report_type: selectedType,
        environment: env,
        hours,
        export_format: 'JSON',
      });
      setPreview(res);
      await loadAll();
    } catch (e: any) {
      setMsg(e.message || 'Failed to generate report');
    }
  };

  const handleDownload = async (fmt: 'PDF' | 'CSV' | 'XLSX' | 'JSON') => {
    const token = localStorage.getItem('netguardian_token');
    const resp = await fetch('/api/v1/reports/generate', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        report_type: selectedType,
        environment: env,
        hours,
        export_format: fmt,
      }),
    });
    if (!resp.ok) {
      setMsg('Export failed (check role permissions).');
      return;
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `netguardian_${selectedType}_${env.toLowerCase()}.${fmt.toLowerCase()}`;
    a.click();
    URL.revokeObjectURL(url);
    await loadAll();
  };

  const handleCreateSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.createReportSchedule({
      name: schedName,
      report_type: selectedType,
      export_format: 'PDF',
      schedule_frequency: schedFreq,
      interval_hours: 24,
      environment: env,
    });
    await loadAll();
  };

  const kpis = dash?.kpis || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div>
          <div className="flex items-center space-x-3">
            <FileBarChart className="w-5 h-5 text-cyan-600 dark:text-cyan-400" />
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">Executive Dashboard &amp; Reporting Center</h1>
            <Badge variant="info">{env}</Badge>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Management KPIs, 10-report catalogue, PDF/CSV/JSON/XLSX exports, and automated scheduled reports.
          </p>
        </div>

        <select value={env} onChange={(e) => setEnv(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-1.5 text-xs font-mono text-slate-700 dark:text-slate-200">
          <option value="SIMULATION">SIMULATION</option>
          <option value="LAB">LAB</option>
          <option value="PRODUCTION">PRODUCTION</option>
        </select>
      </div>

      {msg && <div className="p-3 rounded bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-xs font-mono">{msg}</div>}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <StatCard title="Infrastructure Availability" value={kpis.infrastructure_availability_pct != null ? `${kpis.infrastructure_availability_pct}%` : 'N/A'} subtitle={`${kpis.online_devices ?? 0} / ${kpis.total_devices ?? 0} Online`} icon={Server} color="emerald" />
        <StatCard title="Critical/High Incidents" value={kpis.active_critical_high_incidents ?? 0} subtitle={`Open Sec Detections: ${kpis.open_security_detections ?? 0}`} icon={AlertOctagon} color="rose" />
        <StatCard title="Compliance Score" value={kpis.compliance_score_pct != null ? `${kpis.compliance_score_pct}%` : 'N/A'} subtitle="Config baseline" icon={ShieldCheck} color="cyan" />
        <StatCard title="Completed Changes" value={`${kpis.completed_changes ?? 0} / ${kpis.total_change_requests ?? 0}`} subtitle="Approval-gated" icon={CheckCircle2} color="indigo" />
      </div>

      {/* Report Generator & Preview */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-4">
          <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">Report Catalogue (10 Types)</h2>
          <select value={selectedType} onChange={(e) => setSelectedType(e.target.value)} className="w-full bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-2 text-xs font-mono text-slate-800 dark:text-slate-200">
            {catalog.map((c) => (
              <option key={c.type} value={c.type}>{c.title}</option>
            ))}
          </select>
          <select value={hours} onChange={(e) => setHours(Number(e.target.value))} className="w-full bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-2 text-xs font-mono text-slate-800 dark:text-slate-200">
            <option value={24}>Last 24 Hours</option>
            <option value={168}>Last 7 Days</option>
            <option value={720}>Last 30 Days</option>
          </select>

          {(role === 'admin' || role === 'network_engineer') && (
            <div className="space-y-2">
              <button onClick={handleGeneratePreview} className="w-full py-2 bg-cyan-600 hover:bg-cyan-500 text-white rounded text-xs font-mono font-semibold">
                Generate &amp; Preview Report
              </button>
              <div className="grid grid-cols-4 gap-2 text-xs font-mono">
                {(['PDF', 'CSV', 'XLSX', 'JSON'] as const).map((fmt) => (
                  <button key={fmt} onClick={() => handleDownload(fmt)} className="py-1.5 bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded text-slate-700 dark:text-slate-200 flex items-center justify-center gap-1">
                    <Download className="w-3 h-3" /> {fmt}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="lg:col-span-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">Report Preview &amp; Integrity Metadata</h2>
            {preview && <Badge variant="success">{preview.report_number}</Badge>}
          </div>
          {preview ? (
            <div className="space-y-3 text-xs font-mono">
              <div className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300">
                <div><span className="font-bold">Title:</span> {preview.title}</div>
                <div><span className="font-bold">Environment:</span> {preview.environment} | <span className="font-bold">Sources:</span> {(preview.data_sources || []).join(', ')}</div>
                <div><span className="font-bold">Generated:</span> {preview.generated_at}</div>
              </div>
              <pre className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 max-h-56 overflow-y-auto text-[11px] text-slate-600 dark:text-slate-300">
                {JSON.stringify(preview.rows?.slice(0, 15), null, 2)}
              </pre>
            </div>
          ) : (
            <div className="text-xs font-mono text-slate-500 dark:text-slate-400 py-12 text-center">
              Select a report type and click "Generate &amp; Preview Report".
            </div>
          )}
        </div>
      </div>

      {/* Scheduled Reports & History */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Calendar className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
            <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">Scheduled Reports</h2>
          </div>

          {(role === 'admin' || role === 'network_engineer') && (
            <form onSubmit={handleCreateSchedule} className="flex flex-wrap gap-2 text-xs font-mono">
              <input value={schedName} onChange={(e) => setSchedName(e.target.value)} className="flex-1 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-800 dark:text-slate-200" />
              <select value={schedFreq} onChange={(e) => setSchedFreq(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-800 dark:text-slate-200">
                <option value="DAILY">DAILY</option>
                <option value="WEEKLY">WEEKLY</option>
                <option value="MONTHLY">MONTHLY</option>
              </select>
              <button type="submit" className="px-3 py-1.5 bg-cyan-600 text-white rounded font-semibold">Add Schedule</button>
            </form>
          )}

          <div className="space-y-2 max-h-48 overflow-y-auto text-xs font-mono">
            {schedules.map((s) => (
              <div key={s.id} className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between">
                <div>
                  <div className="font-bold text-slate-900 dark:text-white">{s.name}</div>
                  <div className="text-[10px] text-slate-500 dark:text-slate-400">{s.report_type} · {s.schedule_frequency} · {s.export_format} · Status: {s.last_status}</div>
                </div>
                {(role === 'admin' || role === 'network_engineer') && (
                  <button onClick={() => api.runReportSchedule(s.id).then(loadAll)} className="px-2 py-1 bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded flex items-center gap-1">
                    <Play className="w-3 h-3" /> Run
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-3">
          <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">Generated Report History</h2>
          <div className="space-y-2 max-h-56 overflow-y-auto text-xs font-mono">
            {history.map((h) => (
              <div key={h.id} className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex justify-between items-center">
                <div>
                  <div className="font-bold text-cyan-600 dark:text-cyan-400">{h.report_number}</div>
                  <div className="text-[11px] text-slate-700 dark:text-slate-300">{h.title} ({h.export_format})</div>
                </div>
                <Badge variant="success">{h.generation_status}</Badge>
              </div>
            ))}
            {history.length === 0 && <div className="text-slate-500 dark:text-slate-400">No reports generated in {env} yet.</div>}
          </div>
        </div>
      </div>
    </div>
  );
};
