import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { StatCard } from '../components/common/StatCard';
import { Badge } from '../components/common/Badge';
import { Network3DCard } from '../components/3d/Network3DCard';
import { FileCheck, ShieldAlert, GitCompare, RefreshCw, Database, AlertTriangle } from 'lucide-react';

export const CompliancePage: React.FC = () => {
  const [overview, setOverview] = useState<any | null>(null);
  const [results, setResults] = useState<any[]>([]);
  const [drifts, setDrifts] = useState<any[]>([]);
  const [devices, setDevices] = useState<any[]>([]);
  const [selectedDevice, setSelectedDevice] = useState<string>('');
  const [envFilter, setEnvFilter] = useState<string>('SIMULATION');
  const [sevFilter, setSevFilter] = useState<string>('');
  const [backups, setBackups] = useState<any[]>([]);
  const [selectedVersion, setSelectedVersion] = useState<any | null>(null);
  const [compareResult, setCompareResult] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);

  const loadAll = async () => {
    const [ov, res, dr, devs] = await Promise.all([
      api.getComplianceOverview(envFilter || undefined).catch(() => null),
      api.getComplianceResults({
        environment: envFilter || undefined,
        device_id: selectedDevice || undefined,
        severity: sevFilter || undefined,
      }).catch(() => []),
      api.getDriftHistory(envFilter || undefined).catch(() => []),
      api.getDevices().catch(() => []),
    ]);
    setOverview(ov);
    setResults(res || []);
    setDrifts(dr || []);
    setDevices(devs || []);
    if (!selectedDevice && devs?.length) {
      const sw = devs.find((d: any) => d.device_type === 'l3_switch') || devs[0];
      setSelectedDevice(sw.id);
    }
  };

  useEffect(() => {
    loadAll();
  }, [envFilter, selectedDevice, sevFilter]);

  useEffect(() => {
    if (selectedDevice) {
      api.getDeviceBackups(selectedDevice, envFilter || undefined).then(setBackups).catch(() => setBackups([]));
    }
  }, [selectedDevice, envFilter]);

  const handleEvaluateCampus = async () => {
    setBusy(true);
    try {
      await api.evaluateCampusCompliance(envFilter || 'SIMULATION');
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const handleBackupNow = async () => {
    if (!selectedDevice) return;
    setBusy(true);
    try {
      await api.createConfigBackup({ device_id: selectedDevice, environment: envFilter || 'SIMULATION' });
      const bks = await api.getDeviceBackups(selectedDevice, envFilter || undefined);
      setBackups(bks);
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const handleViewVersion = async (id: string) => {
    const detail = await api.getConfigVersionDetail(id);
    setSelectedVersion(detail);
  };

  const handleCompareLatestTwo = async () => {
    if (backups.length < 2) return;
    const cmp = await api.compareConfigVersions(backups[1].id, backups[0].id);
    setCompareResult(cmp);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div>
          <div className="flex items-center space-x-3">
            <FileCheck className="w-5 h-5 text-cyan-600 dark:text-cyan-400" />
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">Configuration Backup, Compliance &amp; Drift</h1>
            <Badge variant="info">SOURCE: {envFilter || 'ALL'}</Badge>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Versioned configuration backups with secret redaction, rule-based compliance evaluation, and baseline drift detection.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
          <select value={envFilter} onChange={(e) => setEnvFilter(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-700 dark:text-slate-200">
            <option value="SIMULATION">SIMULATION</option>
            <option value="LAB">LAB</option>
            <option value="PRODUCTION">PRODUCTION</option>
          </select>
          <select value={sevFilter} onChange={(e) => setSevFilter(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-700 dark:text-slate-200">
            <option value="">All Severities</option>
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
          </select>
          <button
            onClick={handleEvaluateCampus}
            disabled={busy}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-white rounded font-semibold"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busy ? 'animate-spin' : ''}`} />
            <span>Evaluate Campus</span>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard title="Compliance Score" value={overview ? `${overview.overall_compliance_score}%` : '—'} subtitle={`Evaluated rules: ${overview?.total_evaluations ?? 0}`} icon={FileCheck} color="cyan" />
        <StatCard title="Critical/High Findings" value={overview?.critical_findings ?? 0} subtitle={`Non-compliant: ${overview?.non_compliant ?? 0}`} icon={ShieldAlert} color="rose" />
        <StatCard title="Unresolved Drifts" value={overview?.unresolved_drifts ?? drifts.length} subtitle="Baseline vs running-config" icon={AlertTriangle} color="amber" />
        <StatCard title="Device Backups" value={backups.length} subtitle="Redacted version history" icon={Database} color="emerald" />
      </div>

      <Network3DCard
        title="3D Configuration Drift & Compliance Map"
        subtitle="Highlights devices with unresolved configuration drift"
        nodes={devices}
        mode="security"
        highlightIds={drifts.filter((d) => d.status === 'unresolved').map((d) => d.device_id)}
        heightClass="h-56"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Compliance Findings Table */}
        <div className="lg:col-span-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
            <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">Compliance Rule Evaluations</h2>
            <select
              value={selectedDevice}
              onChange={(e) => setSelectedDevice(e.target.value)}
              className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2 py-1 text-xs font-mono text-slate-700 dark:text-slate-200"
            >
              <option value="">All Devices</option>
              {devices.slice(0, 30).map((d) => (
                <option key={d.id} value={d.id}>{d.hostname}</option>
              ))}
            </select>
          </div>
          <div className="overflow-x-auto max-h-96 overflow-y-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-50 dark:bg-slate-950 text-slate-500 dark:text-slate-400 uppercase text-[10px] border-b border-slate-200 dark:border-slate-800 sticky top-0">
                <tr>
                  <th className="p-3">Rule</th>
                  <th className="p-3">Device</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Severity</th>
                  <th className="p-3">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {results.slice(0, 60).map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="p-3 font-bold text-cyan-600 dark:text-cyan-400">{r.rule_id}</td>
                    <td className="p-3 text-slate-700 dark:text-slate-300">{r.hostname}</td>
                    <td className="p-3">
                      <Badge variant={r.status === 'COMPLIANT' ? 'success' : r.status === 'NON_COMPLIANT' ? 'danger' : r.status === 'WARNING' ? 'warning' : 'neutral'}>
                        {r.status}
                      </Badge>
                    </td>
                    <td className="p-3 text-slate-500 dark:text-slate-400">{r.severity}</td>
                    <td className="p-3 text-slate-700 dark:text-slate-300 max-w-xs truncate" title={r.evidence}>{r.evidence}</td>
                  </tr>
                ))}
                {results.length === 0 && (
                  <tr><td colSpan={5} className="p-8 text-center text-slate-500 dark:text-slate-400">Click "Evaluate Campus" to run compliance checks.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Version History & Comparison */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">Backup Versions</h2>
            <div className="flex gap-1.5">
              <button onClick={handleBackupNow} disabled={busy || !selectedDevice} className="px-2.5 py-1 bg-cyan-600 hover:bg-cyan-500 text-white rounded text-[11px] font-mono">
                Backup Now
              </button>
              {backups.length >= 2 && (
                <button onClick={handleCompareLatestTwo} className="px-2.5 py-1 bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 rounded text-[11px] font-mono flex items-center gap-1">
                  <GitCompare className="w-3 h-3" /> Diff
                </button>
              )}
            </div>
          </div>

          <div className="space-y-2 max-h-48 overflow-y-auto">
            {backups.map((b) => (
              <div
                key={b.id}
                onClick={() => handleViewVersion(b.id)}
                className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 cursor-pointer hover:border-cyan-500 text-xs font-mono"
              >
                <div className="flex justify-between">
                  <span className="font-bold text-cyan-600 dark:text-cyan-400">v{b.version_number} ({b.config_type})</span>
                  <Badge variant="info">{b.source_environment}</Badge>
                </div>
                <div className="text-[10px] text-slate-500 dark:text-slate-400 mt-1 truncate">
                  Hash: {b.content_hash.slice(0, 16)}… · {b.created_by}
                </div>
              </div>
            ))}
          </div>

          {compareResult && (
            <div className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-[11px] font-mono">
              <div className="font-bold text-slate-900 dark:text-white mb-1">
                Diff: {compareResult.unchanged ? 'Unchanged' : `${compareResult.total_differences} changes`}
              </div>
              <pre className="whitespace-pre-wrap text-slate-600 dark:text-slate-300 max-h-36 overflow-y-auto">
                {compareResult.unified_diff || 'No differences.'}
              </pre>
            </div>
          )}

          {selectedVersion && (
            <div className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-[11px] font-mono">
              <div className="font-bold text-slate-900 dark:text-white mb-1">
                v{selectedVersion.version_number} (Redacted View)
              </div>
              <pre className="whitespace-pre-wrap text-slate-600 dark:text-slate-300 max-h-44 overflow-y-auto">
                {selectedVersion.content}
              </pre>
            </div>
          )}
        </div>
      </div>

      {/* Drift History */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold mb-3">Detected Configuration Drift History</h2>
        {drifts.length === 0 ? (
          <div className="text-xs font-mono text-slate-500 dark:text-slate-400">No configuration drift events recorded in {envFilter}.</div>
        ) : (
          <div className="space-y-2">
            {drifts.map((d) => (
              <div key={d.id} className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs font-mono flex flex-col md:flex-row md:items-center justify-between gap-2">
                <div>
                  <span className="font-bold text-slate-900 dark:text-white">{d.hostname}</span>
                  <span className="ml-2 text-slate-500 dark:text-slate-400">({d.source_environment})</span>
                  <div className="text-[11px] text-slate-600 dark:text-slate-300 mt-1">{d.diff_text?.slice(0, 140)}</div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={d.severity === 'CRITICAL' || d.severity === 'HIGH' ? 'danger' : 'warning'}>{d.severity}</Badge>
                  <Badge variant="neutral">{d.status}</Badge>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
