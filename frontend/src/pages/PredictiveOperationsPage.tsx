import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { Badge } from '../components/common/Badge';
import { Activity, ShieldAlert, PauseCircle, PlayCircle, OctagonAlert, Gauge, RefreshCw } from 'lucide-react';

export const PredictiveOperationsPage: React.FC = () => {
  const [failures, setFailures] = useState<any | null>(null);
  const [accuracy, setAccuracy] = useState<any | null>(null);
  const [capacity, setCapacity] = useState<any | null>(null);
  const [policies, setPolicies] = useState<any[]>([]);
  const [control, setControl] = useState<any | null>(null);
  const [executions, setExecutions] = useState<any[]>([]);
  const [forecastDays, setForecastDays] = useState(30);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadAll = async (days = forecastDays) => {
    const [fl, ac, cp, pl, ct, ex] = await Promise.all([
      api.getPredictiveFailures(24, 120).catch(() => null),
      api.getPredictionAccuracy().catch(() => null),
      api.getCapacityAnalysis(days, 'SIMULATION').catch(() => null),
      api.getSelfHealingPolicies().catch(() => []),
      api.getAutomationControl().catch(() => null),
      api.getSelfHealingExecutions(20).catch(() => []),
    ]);
    setFailures(fl);
    setAccuracy(ac);
    setCapacity(cp);
    setPolicies(pl || []);
    setControl(ct);
    setExecutions(ex || []);
  };

  useEffect(() => {
    loadAll(forecastDays);
  }, [forecastDays]);

  const handleControl = async (action: string) => {
    try {
      await api.updateAutomationControl(action);
      setStatusMsg(`Automation control updated: ${action}`);
      loadAll();
    } catch (e: any) {
      setStatusMsg(`Control update denied: ${e?.message || String(e)}`);
    }
  };

  const handleTogglePolicy = async (policyKey: string, current: boolean) => {
    try {
      await api.toggleSelfHealingPolicy(policyKey, !current);
      setStatusMsg(`Policy ${policyKey} ${!current ? 'enabled' : 'disabled'}.`);
      loadAll();
    } catch (e: any) {
      setStatusMsg(`Policy toggle denied: ${e?.message || String(e)}`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div>
          <div className="flex items-center space-x-3">
            <Activity className="w-5 h-5 text-cyan-500" />
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">Predictive Operations &amp; Self-Healing Center</h1>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Early failure forecasts (PREDICTED), capacity bottlenecks, and circuit-breaker-protected remediation policies.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={control?.emergency_stopped ? 'danger' : control?.global_paused ? 'warning' : 'success'}>
            {control?.emergency_stopped ? 'EMERGENCY STOPPED' : control?.global_paused ? 'PAUSED' : 'ACTIVE'}
          </Badge>
          <Badge variant={control?.circuit_breaker_open ? 'danger' : 'info'}>
            BREAKER: {control?.circuit_breaker_open ? 'OPEN' : 'CLOSED'}
          </Badge>
        </div>
      </div>

      {statusMsg && (
        <div className="p-3 rounded bg-white dark:bg-slate-900 border border-cyan-700/50 text-xs font-mono text-cyan-400">
          {statusMsg}
        </div>
      )}

      {/* Global Automation Safety Controls */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="text-xs font-mono text-slate-600 dark:text-slate-300">
          Consecutive Failures: <span className="font-bold">{control?.consecutive_failures ?? 0}</span> / {control?.max_consecutive_failures ?? 3}
        </div>
        <div className="flex flex-wrap gap-2 text-xs font-mono">
          <button onClick={() => handleControl('PAUSE')} className="px-3 py-1.5 rounded bg-amber-600 hover:bg-amber-500 text-white flex items-center gap-1">
            <PauseCircle className="w-3.5 h-3.5" /> Pause
          </button>
          <button onClick={() => handleControl('RESUME')} className="px-3 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1">
            <PlayCircle className="w-3.5 h-3.5" /> Resume
          </button>
          <button onClick={() => handleControl('EMERGENCY_STOP')} className="px-3 py-1.5 rounded bg-rose-600 hover:bg-rose-500 text-white flex items-center gap-1">
            <OctagonAlert className="w-3.5 h-3.5" /> Emergency Stop
          </button>
          <button onClick={() => handleControl('RESET_BREAKER')} className="px-3 py-1.5 rounded bg-slate-700 hover:bg-slate-600 text-white flex items-center gap-1">
            <RefreshCw className="w-3.5 h-3.5" /> Reset Breaker
          </button>
        </div>
      </div>

      {/* Predictive Failure Risks & Model Accuracy */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-mono uppercase font-bold text-slate-700 dark:text-slate-300 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-amber-500" />
              <span>Predictive Failure Warnings (PREDICTED)</span>
            </h2>
            <Badge variant="neutral">{failures?.status || 'LOADING'}</Badge>
          </div>
          {(failures?.predictions || []).length === 0 ? (
            <div className="text-xs font-mono text-slate-500 py-6 text-center">
              {failures?.status === 'INSUFFICIENT_DATA'
                ? 'INSUFFICIENT_DATA: Collect >= 3 telemetry samples per device to generate forecasts.'
                : 'No predictive warnings in the current horizon.'}
            </div>
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto text-xs font-mono">
              {(failures?.predictions || []).slice(0, 12).map((p: any, i: number) => (
                <div key={i} className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
                  <div>
                    <span className="font-bold text-slate-800 dark:text-slate-200">{p.target_name}</span>
                    <span className="text-slate-500 ml-2">{p.prediction_type}</span>
                    <div className="text-[11px] text-slate-500">
                      Predicted: {p.predicted_value ?? 'N/A'} | Freshness: {p.data_freshness} | Env: {p.environment}
                    </div>
                  </div>
                  <Badge variant={p.risk_level === 'CRITICAL' ? 'danger' : p.risk_level === 'WARNING' ? 'warning' : 'info'}>
                    {p.risk_level}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-3">
          <h2 className="text-xs font-mono uppercase font-bold text-slate-700 dark:text-slate-300 flex items-center gap-2">
            <Gauge className="w-4 h-4 text-cyan-500" />
            <span>Model Performance &amp; Capacity</span>
          </h2>
          <div className="text-xs font-mono space-y-1.5 text-slate-600 dark:text-slate-400">
            <div>Accuracy Status: <span className="font-bold">{accuracy?.status || 'INSUFFICIENT_DATA'}</span></div>
            <div>Evaluated Predictions: {accuracy?.evaluated_count ?? 0}</div>
            <div>Precision: {accuracy?.precision ?? 'N/A'} | Recall: {accuracy?.recall ?? 'N/A'}</div>
            <div>Model Drift: {accuracy?.model_drift_detected ? 'DETECTED' : 'NONE'}</div>
          </div>
          <div className="pt-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
            <div className="flex items-center justify-between text-xs font-mono">
              <span>Capacity Horizon:</span>
              <select
                value={forecastDays}
                onChange={(e) => setForecastDays(Number(e.target.value))}
                className="px-2 py-1 rounded bg-slate-100 dark:bg-slate-950 border border-slate-300 dark:border-slate-700"
              >
                <option value={7}>7 days</option>
                <option value={30}>30 days</option>
                <option value={90}>90 days</option>
                <option value={180}>180 days</option>
              </select>
            </div>
            <div className="text-xs font-mono text-slate-500">
              Bottlenecks detected: {capacity?.bottlenecks?.length ?? 0} | Recommendations: {capacity?.recommendations?.length ?? 0}
            </div>
          </div>
        </div>
      </div>

      {/* Self-Healing Policies & Execution History */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-3">
          <h2 className="text-xs font-mono uppercase font-bold text-slate-700 dark:text-slate-300">Self-Healing Policies</h2>
          <div className="space-y-2 text-xs font-mono">
            {policies.map((p) => (
              <div key={p.policy_key} className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
                <div>
                  <div className="font-bold text-slate-800 dark:text-slate-200">{p.name}</div>
                  <div className="text-[11px] text-slate-500">
                    {p.safety_level} | Env: {p.allowed_environment} | Op: {p.operation}
                  </div>
                </div>
                <button
                  onClick={() => handleTogglePolicy(p.policy_key, p.enabled)}
                  className={`px-2.5 py-1 rounded text-white ${p.enabled ? 'bg-emerald-600' : 'bg-slate-600'}`}
                >
                  {p.enabled ? 'Enabled' : 'Disabled'}
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-3">
          <h2 className="text-xs font-mono uppercase font-bold text-slate-700 dark:text-slate-300">Self-Healing Execution History</h2>
          {executions.length === 0 ? (
            <div className="text-xs font-mono text-slate-500 py-6 text-center">No self-healing executions recorded yet.</div>
          ) : (
            <div className="space-y-2 max-h-60 overflow-y-auto text-xs font-mono">
              {executions.map((ex) => (
                <div key={ex.id} className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-slate-800 dark:text-slate-200">{ex.policy_key}</div>
                    <div className="text-[11px] text-slate-500">{ex.device_id} • {ex.safety_level}</div>
                  </div>
                  <Badge variant={ex.status === 'RECOVERY_VERIFIED' ? 'success' : ex.status === 'BLOCKED' || ex.status === 'FAILED' ? 'danger' : 'info'}>
                    {ex.status}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
