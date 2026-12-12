import React, { lazy, Suspense, useEffect, useState } from 'react';
import { api } from '../services/api';
import { Badge } from '../components/common/Badge';
import { useReducedMotion, useWebGL } from '../hooks/use3D';
import { Enterprise2DFallback } from '../components/3d/EnterpriseNetworkScene';
import { Play, Pause, SkipForward, RotateCcw, Maximize2, EyeOff, Eye, Clapperboard } from 'lucide-react';

const EnterpriseNetworkScene = lazy(() =>
  import('../components/3d/EnterpriseNetworkScene').then((m) => ({ default: m.EnterpriseNetworkScene }))
);

export const ScenarioCenterPage: React.FC = () => {
  const webgl = useWebGL();
  const reducedMotion = useReducedMotion();

  const [topo, setTopo] = useState<any | null>(null);
  const [scenarios, setScenarios] = useState<any[]>([]);
  const [selectedKey, setSelectedKey] = useState('PRIMARY_CORE_FAILURE');
  const [seed, setSeed] = useState(42);
  const [runData, setRunData] = useState<any | null>(null);
  const [stageIdx, setStageIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [fullscreen, setFullscreen] = useState(false);
  const [hideControls, setHideControls] = useState(false);

  useEffect(() => {
    Promise.all([
      api.getEnterpriseTopology().catch(() => null),
      api.getScenarios().catch(() => []),
    ]).then(([t, sc]) => {
      setTopo(t);
      setScenarios(sc || []);
    });
  }, []);

  const loadScenario = async (key = selectedKey, s = seed) => {
    const res = await api.runScenario(key, s).catch(() => null);
    setRunData(res);
    setStageIdx(0);
    setPlaying(false);
  };

  useEffect(() => {
    loadScenario(selectedKey, seed);
  }, [selectedKey]);

  useEffect(() => {
    if (!playing || !runData?.stages?.length) return;
    const ms = Math.round(2200 / speed);
    const id = setInterval(() => {
      setStageIdx((prev) => {
        if (prev >= runData.stages.length - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, ms);
    return () => clearInterval(id);
  }, [playing, speed, runData]);

  const currentStage = runData?.stages?.[stageIdx] || null;
  const nodes = topo?.nodes || [];
  const links = topo?.links || [];

  return (
    <div className="space-y-6">
      {!hideControls && (
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
          <div>
            <div className="flex items-center space-x-3">
              <Clapperboard className="w-5 h-5 text-cyan-600 dark:text-cyan-400" />
              <h1 className="text-lg font-bold text-slate-900 dark:text-white">Animated Scenario Demonstration Center</h1>
              <Badge variant="info">HYPOTHETICAL_SIMULATION</Badge>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              Deterministic 7-stage failure, redundancy failover, RCA intelligence, and recovery playback.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
            <select value={selectedKey} onChange={(e) => setSelectedKey(e.target.value)} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2.5 py-1.5 text-slate-700 dark:text-slate-200 max-w-xs">
              {scenarios.map((s) => (
                <option key={s.key} value={s.key}>{s.title} ({s.category})</option>
              ))}
            </select>
            <input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} className="w-20 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2 py-1.5 text-slate-700 dark:text-slate-200" title="Random Seed" />
            <button onClick={() => loadScenario(selectedKey, seed)} className="px-3 py-1.5 bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded text-slate-700 dark:text-slate-200">
              Load Seed
            </button>
            <button onClick={() => setFullscreen(!fullscreen)} className="px-3 py-1.5 bg-cyan-600 text-white rounded flex items-center gap-1">
              <Maximize2 className="w-3.5 h-3.5" /> {fullscreen ? 'Exit' : 'Presentation'}
            </button>
          </div>
        </div>
      )}

      <div className={`${fullscreen ? 'fixed inset-3 z-50 bg-slate-950 p-4 rounded-xl border border-slate-800 flex flex-col gap-3' : 'space-y-4'}`}>
        {/* Presentation Header */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold text-slate-900 dark:text-white">{runData?.title || 'Scenario'}</span>
              <Badge variant={runData?.severity === 'CRITICAL' ? 'danger' : 'warning'}>{runData?.severity || 'SIM'}</Badge>
              <Badge variant="info">Stage {currentStage?.stage_number || 1}/7: {currentStage?.stage_name}</Badge>
            </div>
            <p className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-1">{currentStage?.description}</p>
          </div>

          <div className="flex items-center gap-2 font-mono text-xs">
            {!hideControls && (
              <>
                <button onClick={() => setPlaying(!playing)} className="px-3 py-1.5 bg-cyan-600 text-white rounded flex items-center gap-1">
                  {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                  <span>{playing ? 'Pause' : 'Play'}</span>
                </button>
                <button onClick={() => setStageIdx((p) => Math.min(p + 1, (runData?.stages?.length || 1) - 1))} className="px-2.5 py-1.5 bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded text-slate-700 dark:text-slate-200 flex items-center gap-1">
                  <SkipForward className="w-3.5 h-3.5" /> Step
                </button>
                <button onClick={() => { setPlaying(false); setStageIdx(0); }} className="px-2.5 py-1.5 bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded text-slate-700 dark:text-slate-200 flex items-center gap-1">
                  <RotateCcw className="w-3.5 h-3.5" /> Reset
                </button>
                <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded px-2 py-1.5 text-slate-700 dark:text-slate-200">
                  <option value={0.5}>0.5x</option>
                  <option value={1}>1x</option>
                  <option value={2}>2x</option>
                </select>
              </>
            )}
            <button onClick={() => setHideControls(!hideControls)} className="p-1.5 rounded border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300" title="Toggle Controls">
              {hideControls ? <Eye className="w-4 h-4" /> : <EyeOff className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* 3D Animated Canvas */}
        <div className={`${fullscreen ? 'flex-1' : 'h-96'} bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden relative`}>
          {webgl && !reducedMotion ? (
            <Suspense fallback={<div className="h-full flex items-center justify-center text-xs font-mono text-slate-400">Loading 3D Scenario…</div>}>
              <EnterpriseNetworkScene
                nodes={nodes}
                links={links}
                faultedIds={currentStage?.faulted_device_ids || []}
                degradedIds={currentStage?.degraded_device_ids || []}
                alternateIds={currentStage?.alternate_device_ids || []}
                affectedLinkIds={currentStage?.affected_link_ids || []}
                reducedMotion={reducedMotion}
              />
            </Suspense>
          ) : (
            <Enterprise2DFallback nodes={nodes} faultedIds={currentStage?.faulted_device_ids || []} />
          )}

          <div className="absolute top-3 left-3 bg-slate-900/90 border border-slate-700 rounded px-3 py-1.5 text-xs font-mono text-slate-100">
            Simulated Health: <span className="font-bold text-cyan-400">{currentStage?.simulated_health_pct ?? 98}%</span>
          </div>
        </div>

        {/* Stage Timeline & RCA Report */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4">
            <div className="text-xs font-mono uppercase text-slate-500 dark:text-slate-400 font-bold mb-2">7-Stage Scenario Timeline</div>
            <div className="grid grid-cols-2 sm:grid-cols-7 gap-2 text-[11px] font-mono">
              {(runData?.stages || []).map((st: any, idx: number) => (
                <button
                  key={st.stage_number}
                  onClick={() => { setPlaying(false); setStageIdx(idx); }}
                  className={`p-2 rounded border text-left transition-colors ${
                    idx === stageIdx
                      ? 'bg-cyan-600 text-white border-cyan-500'
                      : idx < stageIdx
                      ? 'bg-emerald-50 dark:bg-emerald-950/30 border-emerald-300 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300'
                      : 'bg-slate-50 dark:bg-slate-950 border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400'
                  }`}
                >
                  <div className="font-bold">#{st.stage_number}</div>
                  <div className="truncate">{st.stage_name}</div>
                </button>
              ))}
            </div>
          </div>

          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 text-xs font-mono space-y-1.5">
            <div className="uppercase text-slate-500 dark:text-slate-400 font-bold">RCA &amp; Impact Summary</div>
            <div className="text-slate-800 dark:text-slate-200">{runData?.rca_summary}</div>
            <div className="text-slate-500 dark:text-slate-400">
              Failover: {runData?.has_failover ? 'YES' : 'NO'} · Confidence: {runData?.confidence_pct}% · Est. Downtime: {runData?.metrics?.estimated_downtime_seconds}s
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
