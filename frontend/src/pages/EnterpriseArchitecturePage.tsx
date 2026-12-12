import React, { lazy, Suspense, useEffect, useState } from 'react';
import { api } from '../services/api';
import { StatCard } from '../components/common/StatCard';
import { Badge } from '../components/common/Badge';
import { useReducedMotion, useWebGL } from '../hooks/use3D';
import { Enterprise2DFallback } from '../components/3d/EnterpriseNetworkScene';
import { Globe, Layers, ShieldCheck, Route, RefreshCw, Maximize2, RotateCcw } from 'lucide-react';

const EnterpriseNetworkScene = lazy(() =>
  import('../components/3d/EnterpriseNetworkScene').then((m) => ({ default: m.EnterpriseNetworkScene }))
);

export const EnterpriseArchitecturePage: React.FC = () => {
  const webgl = useWebGL();
  const reducedMotion = useReducedMotion();

  const [topo, setTopo] = useState<any | null>(null);
  const [vlanPlan, setVlanPlan] = useState<any | null>(null);
  const [validation, setValidation] = useState<any | null>(null);
  const [layerFilter, setLayerFilter] = useState('ALL');
  const [selectedNode, setSelectedNode] = useState<any | null>(null);
  const [resetSignal, setResetSignal] = useState(0);
  const [fullscreen, setFullscreen] = useState(false);

  // Conceptual path tracer
  const [srcId, setSrcId] = useState('ENT-PC-CSE-01');
  const [dstId, setDstId] = useState('ENT-DC-DB-01');
  const [pathResult, setPathResult] = useState<any | null>(null);

  useEffect(() => {
    Promise.all([
      api.getEnterpriseTopology().catch(() => null),
      api.getEnterpriseVlansIpPlan().catch(() => null),
      api.validateEnterpriseTopology().catch(() => null),
    ]).then(([t, vp, val]) => {
      setTopo(t);
      setVlanPlan(vp);
      setValidation(val);
    });
  }, []);

  const handleTracePath = async () => {
    const res = await api.traceEnterprisePath(srcId, dstId).catch(() => null);
    setPathResult(res);
  };

  const nodes = topo?.nodes || [];
  const links = topo?.links || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div>
          <div className="flex items-center space-x-3">
            <Globe className="w-5 h-5 text-cyan-600 dark:text-cyan-400" />
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">Enterprise Network Architecture &amp; IP/VLAN Plan</h1>
            <Badge variant="info">HYPOTHETICAL_SIMULATION</Badge>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Multi-layer campus, data center, dual-ISP WAN, branch VPN, security zones, and conceptual hybrid cloud topology.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
          <select value={layerFilter} onChange={(e) => setLayerFilter(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-700 dark:text-slate-200">
            <option value="ALL">All Layers</option>
            <option value="CORE">Core Layer</option>
            <option value="DISTRIBUTION">Distribution Layer</option>
            <option value="ACCESS">Access Layer</option>
            <option value="DATACENTER">Data Center</option>
            <option value="WAN">WAN / ISP</option>
            <option value="BRANCH">Branch Offices</option>
            <option value="SECURITY">Security Zones</option>
            <option value="CLOUD">Hybrid Cloud</option>
          </select>
          <button onClick={() => setResetSignal((x) => x + 1)} className="px-2.5 py-1.5 bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded text-slate-700 dark:text-slate-200 flex items-center gap-1">
            <RotateCcw className="w-3.5 h-3.5" /> Reset Camera
          </button>
          <button onClick={() => setFullscreen(!fullscreen)} className="px-2.5 py-1.5 bg-cyan-600 text-white rounded flex items-center gap-1">
            <Maximize2 className="w-3.5 h-3.5" /> {fullscreen ? 'Exit Fullscreen' : 'Fullscreen'}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <StatCard title="Enterprise Devices" value={topo?.summary?.total_devices ?? 0} subtitle="Hypothetical multi-tier" icon={Globe} color="cyan" />
        <StatCard title="Interconnect Links" value={topo?.summary?.total_links ?? 0} subtitle="Dual-homed & redundant" icon={RefreshCw} color="emerald" />
        <StatCard title="VLANs / Subnets" value={vlanPlan?.vlans?.length ?? 12} subtitle="VLAN 10/20/30 preserved" icon={Layers} color="indigo" />
        <StatCard title="Topology Validation" value={validation?.valid ? 'VALID' : 'CHECK'} subtitle={`Errors: ${validation?.summary?.critical_errors ?? 0} | Warnings: ${validation?.summary?.warnings ?? 0}`} icon={ShieldCheck} color={validation?.valid ? 'emerald' : 'rose'} />
      </div>

      {/* 3D Enterprise Scene */}
      <div className={`${fullscreen ? 'fixed inset-4 z-50' : 'h-[420px]'} relative bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden shadow-xl`}>
        {webgl && !reducedMotion ? (
          <Suspense fallback={<div className="h-full flex items-center justify-center text-xs font-mono text-slate-400">Loading 3D Enterprise Scene…</div>}>
            <EnterpriseNetworkScene
              nodes={nodes}
              links={links}
              layerFilter={layerFilter}
              pathDeviceIds={pathResult?.path?.map((p: any) => p.id) || []}
              pathLinkIds={pathResult?.link_ids || []}
              reducedMotion={reducedMotion}
              onSelectNode={setSelectedNode}
              resetSignal={resetSignal}
            />
          </Suspense>
        ) : (
          <Enterprise2DFallback nodes={nodes} />
        )}

        {selectedNode && (
          <div className="absolute top-3 right-3 bg-slate-900/95 border border-slate-700 rounded-lg p-3.5 text-xs font-mono text-slate-100 w-64 shadow-xl">
            <div className="flex justify-between items-center mb-2">
              <span className="font-bold text-cyan-400">{selectedNode.hostname}</span>
              <button onClick={() => setSelectedNode(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="space-y-1 text-[11px] text-slate-300">
              <div>Layer: {selectedNode.layer}</div>
              <div>Type: {selectedNode.device_type}</div>
              <div>Zone: {selectedNode.security_zone}</div>
              <div>IP: {selectedNode.management_ip}</div>
              <div>HA Role: {selectedNode.ha_role}</div>
              <div>Building: {selectedNode.building}</div>
            </div>
          </div>
        )}
      </div>

      {/* Conceptual Packet Path Tracer */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Route className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">Conceptual Traffic Path Tracer (Simulated)</h2>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
            <select value={srcId} onChange={(e) => setSrcId(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-700 dark:text-slate-200">
              {nodes.map((n: any) => <option key={n.id} value={n.id}>{n.hostname}</option>)}
            </select>
            <span className="text-slate-400">→</span>
            <select value={dstId} onChange={(e) => setDstId(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-700 dark:text-slate-200">
              {nodes.map((n: any) => <option key={n.id} value={n.id}>{n.hostname}</option>)}
            </select>
            <button onClick={handleTracePath} className="px-3 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-white rounded font-semibold">
              Animate Path
            </button>
          </div>
        </div>

        {pathResult && (
          <div className="p-3 rounded bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs font-mono space-y-1.5">
            <div className="text-slate-700 dark:text-slate-300">
              <span className="font-bold text-cyan-600 dark:text-cyan-400">{pathResult.classification}</span> · Hops: {pathResult.hop_count} · Est. Latency: {pathResult.estimated_latency_ms} ms · Firewall Inspected: {String(pathResult.firewall_inspected)}
            </div>
            <div className="text-slate-500 dark:text-slate-400">
              Path: {(pathResult.path || []).map((p: any) => `${p.hostname} (${p.security_zone})`).join(' → ')}
            </div>
          </div>
        )}
      </div>

      {/* VLAN & IP Addressing Plan Table */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 dark:border-slate-800 text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold">
          Enterprise VLAN &amp; IP Addressing Plan (Non-Overlapping CIDRs)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-50 dark:bg-slate-950 text-slate-500 dark:text-slate-400 uppercase text-[10px] border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="p-3">VLAN</th>
                <th className="p-3">Name</th>
                <th className="p-3">Subnet</th>
                <th className="p-3">Gateway</th>
                <th className="p-3">DHCP Range</th>
                <th className="p-3">Zone</th>
                <th className="p-3">Purpose</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {(vlanPlan?.vlans || []).map((v: any) => (
                <tr key={v.vlan_id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="p-3 font-bold text-cyan-600 dark:text-cyan-400">{v.vlan_id}</td>
                  <td className="p-3 text-slate-800 dark:text-slate-200">{v.name}</td>
                  <td className="p-3 text-slate-700 dark:text-slate-300">{v.subnet}</td>
                  <td className="p-3 text-emerald-600 dark:text-emerald-400">{v.gateway}</td>
                  <td className="p-3 text-slate-500 dark:text-slate-400">{v.dhcp_range}</td>
                  <td className="p-3"><Badge variant="info">{v.security_zone}</Badge></td>
                  <td className="p-3 text-slate-600 dark:text-slate-400">{v.purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
