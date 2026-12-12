import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { StatCard } from '../components/common/StatCard';
import { Badge } from '../components/common/Badge';
import { Network3DCard } from '../components/3d/Network3DCard';
import { useAppStore } from '../store/useAppStore';
import { GitPullRequest, CheckCircle2, Clock, ShieldCheck, RotateCcw, Play, AlertTriangle } from 'lucide-react';

export const ChangeManagementPage: React.FC = () => {
  const { role } = useAppStore();
  const [overview, setOverview] = useState<any | null>(null);
  const [changes, setChanges] = useState<any[]>([]);
  const [selected, setSelected] = useState<any | null>(null);
  const [timeline, setTimeline] = useState<any[]>([]);
  const [devices, setDevices] = useState<any[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Create form
  const [title, setTitle] = useState('');
  const [deviceId, setDeviceId] = useState('');
  const [operation, setOperation] = useState('ENABLE_INTERFACE');
  const [targetInterface, setTargetInterface] = useState('GigabitEthernet0/1');
  const [vlanId, setVlanId] = useState(30);
  const [justification, setJustification] = useState('Scheduled campus network maintenance');
  const [rollbackPlan, setRollbackPlan] = useState('Revert operation via RollbackEngine');

  const loadAll = async () => {
    const [ov, chgs, devs] = await Promise.all([
      api.getChangesOverview().catch(() => null),
      api.getChanges().catch(() => []),
      api.getDevices().catch(() => []),
    ]);
    setOverview(ov);
    setChanges(chgs || []);
    setDevices(devs || []);
    if (!deviceId && devs?.length) {
      const sw = devs.find((d: any) => d.device_type === 'l3_switch') || devs[0];
      setDeviceId(sw.id);
    }
    if (selected) {
      const match = (chgs || []).find((c: any) => c.id === selected.id);
      if (match) {
        setSelected(match);
        api.getChangeTimeline(match.id).then(setTimeline).catch(() => {});
      }
    } else if (chgs?.length) {
      setSelected(chgs[0]);
      api.getChangeTimeline(chgs[0].id).then(setTimeline).catch(() => {});
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const selectChange = async (chg: any) => {
    setSelected(chg);
    setErrorMsg(null);
    const tl = await api.getChangeTimeline(chg.id).catch(() => []);
    setTimeline(tl || []);
  };

  const runAction = async (fn: () => Promise<any>) => {
    setErrorMsg(null);
    try {
      const updated = await fn();
      await loadAll();
      if (updated?.id) await selectChange(updated);
    } catch (e: any) {
      setErrorMsg(e.message || 'Change action failed');
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      const params = operation.includes('VLAN') ? { vlan_id: Number(vlanId) } : {};
      const created = await api.createChange({
        title,
        description: title,
        device_id: deviceId,
        target_environment: 'SIMULATION',
        change_category: operation.includes('VLAN') ? 'Trunk Change' : 'Interface Change',
        operation,
        target_interface: targetInterface || null,
        parameters: params,
        business_justification: justification,
        rollback_plan: rollbackPlan,
      });
      setTitle('');
      setShowCreate(false);
      await loadAll();
      await selectChange(created);
    } catch (e: any) {
      setErrorMsg(e.message || 'Failed to create change request');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div>
          <div className="flex items-center space-x-3">
            <GitPullRequest className="w-5 h-5 text-cyan-600 dark:text-cyan-400" />
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">Enterprise Change Management Center</h1>
            <Badge variant="info">APPROVAL-GATED</Badge>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            DRAFT → SUBMITTED → APPROVED → PRECHECK → READY → EXECUTING → POSTCHECK → COMPLETED (Self-approval blocked)
          </p>
        </div>

        {(role === 'admin' || role === 'network_engineer') && (
          <button
            onClick={() => setShowCreate(!showCreate)}
            className="px-3.5 py-2 bg-cyan-600 hover:bg-cyan-500 text-white rounded text-xs font-mono font-semibold"
          >
            {showCreate ? 'Close Form' : '+ New Change Request'}
          </button>
        )}
      </div>

      {errorMsg && (
        <div className="p-3 rounded bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-xs font-mono">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-4">
        <StatCard title="Total Changes" value={overview?.total ?? 0} icon={GitPullRequest} color="cyan" />
        <StatCard title="Pending Approval" value={overview?.pending_approvals ?? 0} icon={Clock} color="amber" />
        <StatCard title="Approved / Ready" value={overview?.approved ?? 0} icon={ShieldCheck} color="indigo" />
        <StatCard title="In Progress" value={overview?.in_progress ?? 0} icon={Play} color="cyan" />
        <StatCard title="Completed" value={overview?.completed ?? 0} icon={CheckCircle2} color="emerald" />
        <StatCard title="Failed / Rolled Back" value={(overview?.failed ?? 0) + (overview?.rolled_back ?? 0)} icon={RotateCcw} color="rose" />
      </div>

      {showCreate && (
        <form onSubmit={handleCreate} className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 grid grid-cols-1 md:grid-cols-3 gap-4 text-xs font-mono">
          <input required placeholder="Change Title" value={title} onChange={(e) => setTitle(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-2 text-slate-900 dark:text-slate-100" />
          <select value={deviceId} onChange={(e) => setDeviceId(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-2 text-slate-900 dark:text-slate-100">
            {devices.slice(0, 25).map((d) => <option key={d.id} value={d.id}>{d.hostname}</option>)}
          </select>
          <select value={operation} onChange={(e) => setOperation(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-2 text-slate-900 dark:text-slate-100">
            <option value="ENABLE_INTERFACE">ENABLE_INTERFACE</option>
            <option value="DISABLE_INTERFACE">DISABLE_INTERFACE</option>
            <option value="ADD_VLAN_TO_TRUNK">ADD_VLAN_TO_TRUNK</option>
            <option value="REMOVE_VLAN_FROM_TRUNK">REMOVE_VLAN_FROM_TRUNK</option>
          </select>
          <input placeholder="Target Interface (e.g. GigabitEthernet0/1)" value={targetInterface} onChange={(e) => setTargetInterface(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-2 text-slate-900 dark:text-slate-100" />
          <input type="number" placeholder="VLAN ID" value={vlanId} onChange={(e) => setVlanId(Number(e.target.value))} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-2 text-slate-900 dark:text-slate-100" />
          <input required placeholder="Business Justification" value={justification} onChange={(e) => setJustification(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-3 py-2 text-slate-900 dark:text-slate-100" />
          <button type="submit" className="md:col-span-3 py-2 bg-cyan-600 hover:bg-cyan-500 text-white rounded font-bold">
            Create Change Request (DRAFT)
          </button>
        </form>
      )}

      <Network3DCard
        title="3D Change Impact Focus"
        subtitle={selected ? `Target device: ${selected.hostname} (${selected.change_number})` : 'Select a change request to visualize target device'}
        nodes={devices}
        mode="remediation"
        highlightIds={selected?.device_id ? [selected.device_id] : []}
        heightClass="h-52"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Change Queue */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 space-y-2 max-h-[540px] overflow-y-auto">
          <h2 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold mb-2">Change Requests</h2>
          {changes.map((c) => (
            <div
              key={c.id}
              onClick={() => selectChange(c)}
              className={`p-3 rounded border cursor-pointer text-xs font-mono transition-colors ${
                selected?.id === c.id
                  ? 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-500'
                  : 'bg-slate-50 dark:bg-slate-950 border-slate-200 dark:border-slate-800 hover:border-slate-400'
              }`}
            >
              <div className="flex justify-between items-center mb-1">
                <span className="font-bold text-cyan-600 dark:text-cyan-400">{c.change_number}</span>
                <Badge variant={c.state === 'COMPLETED' ? 'success' : c.state === 'FAILED' || c.state === 'REJECTED' ? 'danger' : 'info'}>
                  {c.state}
                </Badge>
              </div>
              <div className="font-semibold text-slate-900 dark:text-slate-100 truncate">{c.title}</div>
              <div className="text-[10px] text-slate-500 dark:text-slate-400 mt-1">
                {c.hostname} · {c.target_environment} · by {c.requested_by}
              </div>
            </div>
          ))}
          {changes.length === 0 && (
            <div className="text-xs font-mono text-slate-500 dark:text-slate-400 py-8 text-center">No change requests created yet.</div>
          )}
        </div>

        {/* Workspace & Timeline */}
        <div className="lg:col-span-2 space-y-4">
          {selected && (
            <>
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-3">
                  <div>
                    <h2 className="text-base font-bold text-slate-900 dark:text-white">{selected.change_number}: {selected.title}</h2>
                    <p className="text-xs font-mono text-slate-500 dark:text-slate-400">
                      Device: {selected.hostname} · Op: {selected.operation} · Env: {selected.target_environment}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs font-mono">
                    {selected.state === 'DRAFT' && (
                      <button onClick={() => runAction(() => api.submitChange(selected.id))} className="px-3 py-1.5 bg-cyan-600 text-white rounded">Submit</button>
                    )}
                    {(selected.state === 'SUBMITTED' || selected.state === 'UNDER_REVIEW') && role === 'admin' && (
                      <>
                        <button onClick={() => runAction(() => api.approveChange(selected.id))} className="px-3 py-1.5 bg-emerald-600 text-white rounded">Approve</button>
                        <button onClick={() => runAction(() => api.rejectChange(selected.id, 'Rejected by CAB'))} className="px-3 py-1.5 bg-rose-600 text-white rounded">Reject</button>
                      </>
                    )}
                    {selected.state === 'APPROVED' && (
                      <button onClick={() => runAction(() => api.precheckChange(selected.id))} className="px-3 py-1.5 bg-indigo-600 text-white rounded">Run Prechecks</button>
                    )}
                    {selected.state === 'READY_FOR_EXECUTION' && (
                      <button onClick={() => runAction(() => api.executeChange(selected.id))} className="px-3 py-1.5 bg-cyan-600 text-white rounded">Execute Change</button>
                    )}
                    {selected.state === 'POSTCHECK' && (
                      <button onClick={() => runAction(() => api.verifyChange(selected.id))} className="px-3 py-1.5 bg-emerald-600 text-white rounded">Verify &amp; Complete</button>
                    )}
                    {['COMPLETED', 'FAILED', 'ROLLBACK_REQUIRED'].includes(selected.state) && (
                      <button onClick={() => runAction(() => api.rollbackChange(selected.id))} className="px-3 py-1.5 bg-amber-600 text-white rounded">Rollback</button>
                    )}
                  </div>
                </div>

                {/* Proposed vs Rollback Comparison */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-mono">
                  <div className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                    <div className="text-[10px] uppercase text-cyan-600 dark:text-cyan-400 font-bold mb-1">Proposed Configuration</div>
                    <pre className="whitespace-pre-wrap text-slate-700 dark:text-slate-300">{selected.proposed_commands}</pre>
                  </div>
                  <div className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
                    <div className="text-[10px] uppercase text-amber-600 dark:text-amber-400 font-bold mb-1">Rollback Configuration</div>
                    <pre className="whitespace-pre-wrap text-slate-700 dark:text-slate-300">{selected.rollback_commands}</pre>
                  </div>
                </div>

                {/* Impact Analysis */}
                <div className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs font-mono">
                  <div className="font-bold text-slate-700 dark:text-slate-300 mb-1 flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
                    Pre-Change Impact Analysis ({selected.impact_analysis?.status || 'UNKNOWN'})
                  </div>
                  <div className="text-slate-600 dark:text-slate-400">
                    Redundant Path: {String(selected.impact_analysis?.redundant_path_available ?? false)} ·
                    Connected Devices: {(selected.impact_analysis?.connected_devices || []).length} ·
                    Dependent Services: {(selected.impact_analysis?.dependent_services || []).join(', ') || 'None'}
                  </div>
                </div>
              </div>

              {/* Change Timeline */}
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
                <h3 className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold mb-3">Change Audit Timeline</h3>
                <div className="space-y-2 max-h-56 overflow-y-auto text-xs font-mono">
                  {timeline.map((t) => (
                    <div key={t.id} className="p-2.5 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex justify-between items-center">
                      <div>
                        <span className="font-bold text-cyan-600 dark:text-cyan-400">{t.action}</span>
                        <span className="text-slate-500 dark:text-slate-400 ml-2">by {t.actor}</span>
                        <span className="text-slate-600 dark:text-slate-300 ml-2">
                          ({t.previous_state || 'INIT'} → {t.new_state})
                        </span>
                      </div>
                      <span className="text-[10px] text-slate-400">{t.timestamp ? new Date(t.timestamp).toLocaleString() : ''}</span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
