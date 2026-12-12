import React, { useMemo, useRef, useState } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls, Line } from '@react-three/drei';
import * as THREE from 'three';

export interface EnterpriseNode {
  id: string;
  hostname: string;
  layer: string;
  device_type: string;
  security_zone: string;
  management_ip: string;
  vlan_id?: number | null;
  building?: string;
  ha_role?: string;
  status?: string;
}

export interface EnterpriseLink {
  id: string;
  source_device_id: string;
  target_device_id: string;
  link_type: string;
  status: string;
  is_redundant?: boolean;
  latency_ms?: number;
}

interface SceneProps {
  nodes: EnterpriseNode[];
  links: EnterpriseLink[];
  layerFilter?: string;
  faultedIds?: string[];
  degradedIds?: string[];
  alternateIds?: string[];
  affectedLinkIds?: string[];
  pathDeviceIds?: string[];
  pathLinkIds?: string[];
  reducedMotion?: boolean;
  onSelectNode?: (node: EnterpriseNode) => void;
  resetSignal?: number;
}

const LAYER_Y: Record<string, number> = {
  CLOUD: 4.0,
  WAN: 3.0,
  SECURITY: 2.0,
  CORE: 1.0,
  DISTRIBUTION: -0.3,
  DATACENTER: -0.6,
  BRANCH: 1.8,
  ACCESS: -2.0,
};

const LAYER_COLORS: Record<string, string> = {
  CLOUD: '#38bdf8',
  WAN: '#6366f1',
  SECURITY: '#f59e0b',
  CORE: '#0ea5e9',
  DISTRIBUTION: '#14b8a6',
  DATACENTER: '#8b5cf6',
  BRANCH: '#ec4899',
  ACCESS: '#10b981',
};

export const NetworkDeviceModel: React.FC<{
  node: EnterpriseNode;
  position: [number, number, number];
  state: 'normal' | 'faulted' | 'degraded' | 'alternate' | 'path';
  reducedMotion?: boolean;
  onHover: (n: EnterpriseNode | null) => void;
  onSelect?: (n: EnterpriseNode) => void;
}> = ({ node, position, state, reducedMotion, onHover, onSelect }) => {
  const ref = useRef<THREE.Mesh>(null);
  const [hovered, setHovered] = useState(false);

  const color =
    state === 'faulted'
      ? '#ef4444'
      : state === 'degraded'
      ? '#f97316'
      : state === 'alternate'
      ? '#22d3ee'
      : state === 'path'
      ? '#38bdf8'
      : LAYER_COLORS[node.layer] || '#0ea5e9';

  const size = node.layer === 'CORE' || node.layer === 'SECURITY' ? 0.34 : node.layer === 'DISTRIBUTION' || node.layer === 'DATACENTER' ? 0.25 : 0.18;

  useFrame((clockState) => {
    if (!ref.current || reducedMotion) return;
    if (state === 'faulted' || state === 'alternate') {
      const s = 1 + Math.sin(clockState.clock.elapsedTime * 5) * 0.16;
      ref.current.scale.setScalar(s);
    } else {
      ref.current.scale.setScalar(hovered ? 1.2 : 1);
    }
  });

  return (
    <mesh
      ref={ref}
      position={position}
      onPointerOver={(e) => {
        e.stopPropagation();
        setHovered(true);
        onHover(node);
        document.body.style.cursor = 'pointer';
      }}
      onPointerOut={() => {
        setHovered(false);
        onHover(null);
        document.body.style.cursor = 'auto';
      }}
      onClick={(e) => {
        e.stopPropagation();
        onSelect?.(node);
      }}
    >
      {node.layer === 'CORE' || node.layer === 'WAN' ? (
        <octahedronGeometry args={[size, 0]} />
      ) : node.layer === 'CLOUD' ? (
        <icosahedronGeometry args={[size, 0]} />
      ) : (
        <boxGeometry args={[size, size, size]} />
      )}
      <meshStandardMaterial
        color={hovered ? '#ffffff' : color}
        emissive={state !== 'normal' || hovered ? color : '#000000'}
        emissiveIntensity={state === 'faulted' ? 0.75 : state === 'alternate' || state === 'path' ? 0.55 : 0.18}
        metalness={0.45}
        roughness={0.35}
      />
    </mesh>
  );
};

export const PacketFlowAnimation: React.FC<{
  points: [number, number, number][];
  reducedMotion?: boolean;
}> = ({ points, reducedMotion }) => {
  const ref = useRef<THREE.Mesh>(null);

  useFrame((state) => {
    if (!ref.current || points.length < 2 || reducedMotion) return;
    const totalSegments = points.length - 1;
    const progress = (state.clock.elapsedTime * 0.45) % 1;
    const scaled = progress * totalSegments;
    const idx = Math.min(Math.floor(scaled), totalSegments - 1);
    const localT = scaled - idx;
    const a = points[idx];
    const b = points[idx + 1];
    ref.current.position.set(
      a[0] + (b[0] - a[0]) * localT,
      a[1] + (b[1] - a[1]) * localT,
      a[2] + (b[2] - a[2]) * localT,
    );
  });

  if (points.length < 2 || reducedMotion) return null;
  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.11, 12, 12]} />
      <meshStandardMaterial color="#38bdf8" emissive="#38bdf8" emissiveIntensity={1.2} />
    </mesh>
  );
};

const EnterpriseSceneInner: React.FC<SceneProps & { onHover: (n: EnterpriseNode | null) => void }> = ({
  nodes,
  links,
  layerFilter = 'ALL',
  faultedIds = [],
  degradedIds = [],
  alternateIds = [],
  affectedLinkIds = [],
  pathDeviceIds = [],
  pathLinkIds = [],
  reducedMotion = false,
  onSelectNode,
  onHover,
}) => {
  const faultSet = useMemo(() => new Set(faultedIds), [faultedIds]);
  const degSet = useMemo(() => new Set(degradedIds), [degradedIds]);
  const altSet = useMemo(() => new Set(alternateIds), [alternateIds]);
  const affLinkSet = useMemo(() => new Set(affectedLinkIds), [affectedLinkIds]);
  const pathNodeSet = useMemo(() => new Set(pathDeviceIds), [pathDeviceIds]);
  const pathLinkSet = useMemo(() => new Set(pathLinkIds), [pathLinkIds]);

  const filteredNodes = useMemo(
    () => (layerFilter === 'ALL' ? nodes : nodes.filter((n) => n.layer === layerFilter)),
    [nodes, layerFilter]
  );

  const { positioned, posMap } = useMemo(() => {
    const byLayer: Record<string, EnterpriseNode[]> = {};
    filteredNodes.forEach((n) => {
      byLayer[n.layer] = byLayer[n.layer] || [];
      byLayer[n.layer].push(n);
    });

    const map = new Map<string, [number, number, number]>();
    const list: Array<{ node: EnterpriseNode; pos: [number, number, number] }> = [];

    Object.entries(byLayer).forEach(([layer, arr]) => {
      const y = LAYER_Y[layer] ?? 0;
      const radius = layer === 'CORE' ? 1.4 : layer === 'BRANCH' ? 6.4 : layer === 'ACCESS' ? 5.2 : 3.4;
      arr.forEach((n, idx) => {
        const angle = (idx / Math.max(arr.length, 1)) * Math.PI * 2;
        const r = arr.length === 1 ? 0 : radius;
        const pos: [number, number, number] = [Math.cos(angle) * r, y, Math.sin(angle) * r];
        map.set(n.id, pos);
        list.push({ node: n, pos });
      });
    });

    return { positioned: list, posMap: map };
  }, [filteredNodes]);

  const pathPoints = useMemo(
    () =>
      pathDeviceIds
        .map((id) => posMap.get(id))
        .filter((p): p is [number, number, number] => p !== undefined),
    [pathDeviceIds, posMap]
  );

  return (
    <>
      <ambientLight intensity={0.6} />
      <pointLight position={[10, 10, 10]} intensity={1.1} color="#38bdf8" />
      <pointLight position={[-10, -8, -10]} intensity={0.6} color="#6366f1" />
      <directionalLight position={[0, 12, 6]} intensity={0.5} />

      {links.map((lk) => {
        const a = posMap.get(lk.source_device_id);
        const b = posMap.get(lk.target_device_id);
        if (!a || !b) return null;
        const isAffected = affLinkSet.has(lk.id);
        const isPath = pathLinkSet.has(lk.id);
        return (
          <Line
            key={lk.id}
            points={[new THREE.Vector3(...a), new THREE.Vector3(...b)]}
            color={isAffected ? '#ef4444' : isPath ? '#38bdf8' : '#334155'}
            lineWidth={isAffected || isPath ? 2.2 : 1}
            transparent
            opacity={isAffected || isPath ? 0.95 : 0.35}
          />
        );
      })}

      {positioned.map(({ node, pos }) => {
        const state = faultSet.has(node.id)
          ? 'faulted'
          : degSet.has(node.id)
          ? 'degraded'
          : altSet.has(node.id)
          ? 'alternate'
          : pathNodeSet.has(node.id)
          ? 'path'
          : 'normal';

        return (
          <NetworkDeviceModel
            key={node.id}
            node={node}
            position={pos}
            state={state}
            reducedMotion={reducedMotion}
            onHover={onHover}
            onSelect={onSelectNode}
          />
        );
      })}

      <PacketFlowAnimation points={pathPoints} reducedMotion={reducedMotion} />

      <OrbitControls enableDamping dampingFactor={0.08} minDistance={4} maxDistance={22} />
    </>
  );
};

export const EnterpriseNetworkScene: React.FC<SceneProps> = (props) => {
  const [hovered, setHovered] = useState<EnterpriseNode | null>(null);

  return (
    <div className="relative w-full h-full">
      <Canvas key={props.resetSignal || 0} camera={{ position: [0, 4.5, 12.5], fov: 50 }} gl={{ antialias: true, alpha: true }}>
        <EnterpriseSceneInner {...props} onHover={setHovered} />
      </Canvas>
      {hovered && (
        <div className="absolute bottom-3 left-3 z-20 pointer-events-none bg-slate-900/95 border border-slate-700 rounded-lg px-3 py-2 text-xs font-mono text-slate-100 shadow-xl">
          <div className="font-bold text-cyan-400">{hovered.hostname}</div>
          <div className="text-[11px] text-slate-300">{hovered.layer} · {hovered.device_type} · Zone: {hovered.security_zone}</div>
          <div className="text-[11px] text-slate-400">{hovered.management_ip} {hovered.vlan_id ? `· VLAN ${hovered.vlan_id}` : ''}</div>
        </div>
      )}
    </div>
  );
};

export const Enterprise2DFallback: React.FC<{ nodes: EnterpriseNode[]; faultedIds?: string[] }> = ({
  nodes,
  faultedIds = [],
}) => {
  const fSet = new Set(faultedIds);
  const sample = nodes.slice(0, 24);
  return (
    <div className="w-full h-full flex flex-col items-center justify-center p-4 bg-slate-950/70">
      <svg viewBox="0 0 240 110" className="w-full h-full max-h-64">
        {sample.map((n, i) => {
          const x = 20 + (i % 8) * 28;
          const y = 20 + Math.floor(i / 8) * 32;
          const color = fSet.has(n.id) ? '#ef4444' : LAYER_COLORS[n.layer] || '#0ea5e9';
          return (
            <g key={n.id}>
              <circle cx={x} cy={y} r={5} fill={color} />
              <text x={x} y={y + 11} textAnchor="middle" fontSize="4.2" fill="#94a3b8">
                {n.hostname.slice(0, 10)}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="text-[10px] font-mono text-slate-400">2D Enterprise Architecture Fallback ({nodes.length} nodes)</div>
    </div>
  );
};
