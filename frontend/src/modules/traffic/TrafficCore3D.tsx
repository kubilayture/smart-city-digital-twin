import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { OrbitControls, PerspectiveCamera } from '@react-three/drei';
import { LocalSceneCanvas } from '../../components/three/LocalSceneCanvas';
import * as THREE from 'three';
import { Gauge } from 'lucide-react';
import { formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { getCongestionColorHex } from './utils';
import type { TrafficSummary } from './types';

interface TrafficOrbitalSceneProps {
  avgSpeedKmh: number;
  congestionIndex: number;
  colorHex: string;
  hasDiversions: boolean;
}

function TrafficOrbitalScene({
  avgSpeedKmh,
  congestionIndex,
  colorHex,
  hasDiversions,
}: TrafficOrbitalSceneProps) {
  const outerRingGroupRef = useRef<THREE.Group>(null);
  const midRingGroupRef = useRef<THREE.Group>(null);
  const innerRingGroupRef = useRef<THREE.Group>(null);
  const coreRef = useRef<THREE.Mesh>(null);
  const outerMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const midMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const coreMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const lightRef = useRef<THREE.PointLight>(null);

  const targetColor = useMemo(() => new THREE.Color(colorHex), [colorHex]);
  const diversionColor = useMemo(() => new THREE.Color('#38bdf8'), []);

  // Precomputed orbital vehicle beads along the 3 concentric highway rings
  const outerBeads = useMemo(
    () =>
      Array.from({ length: 10 }, (_, idx) => {
        const a = (idx / 10) * Math.PI * 2;
        return [Math.cos(a) * 0.92, Math.sin(a) * 0.92, 0] as [number, number, number];
      }),
    [],
  );

  const midBeads = useMemo(
    () =>
      Array.from({ length: 8 }, (_, idx) => {
        const a = (idx / 8) * Math.PI * 2;
        return [Math.cos(a) * 0.68, Math.sin(a) * 0.68, 0] as [number, number, number];
      }),
    [],
  );

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    // Rotation velocity scales smoothly with live average traffic speed
    const speedFactor = Math.max(0.22, Math.min(2.6, avgSpeedKmh / 28));
    const congestionPulse = 1 + Math.sin(t * (2 + congestionIndex / 25)) * 0.05;

    if (outerRingGroupRef.current) {
      outerRingGroupRef.current.rotation.z -= delta * 0.72 * speedFactor;
      outerRingGroupRef.current.rotation.x = 1.08 + Math.sin(t * 0.6) * 0.08;
    }

    if (midRingGroupRef.current) {
      midRingGroupRef.current.rotation.z += delta * 1.05 * speedFactor;
      midRingGroupRef.current.rotation.y = 0.42 + Math.cos(t * 0.5) * 0.1;
    }

    if (innerRingGroupRef.current) {
      innerRingGroupRef.current.rotation.z -= delta * 1.45 * speedFactor;
      innerRingGroupRef.current.rotation.x = -0.68;
    }

    if (coreRef.current) {
      coreRef.current.rotation.y += delta * 0.65 * speedFactor;
      coreRef.current.rotation.x += delta * 0.35;
      coreRef.current.scale.setScalar(congestionPulse);
    }

    const lerpStep = Math.min(1, delta * 4);
    if (outerMatRef.current) {
      outerMatRef.current.color.lerp(targetColor, lerpStep);
      outerMatRef.current.emissive.lerp(targetColor, lerpStep);
    }
    if (midMatRef.current) {
      const midTarget = hasDiversions ? diversionColor : targetColor;
      midMatRef.current.color.lerp(midTarget, lerpStep);
      midMatRef.current.emissive.lerp(midTarget, lerpStep);
    }
    if (coreMatRef.current) {
      coreMatRef.current.color.lerp(targetColor, lerpStep);
      coreMatRef.current.emissive.lerp(targetColor, lerpStep);
    }
    if (lightRef.current) {
      lightRef.current.color.lerp(targetColor, lerpStep);
    }
  });

  return (
    <group position={[0, 0, 0]}>
      <ambientLight intensity={0.45} />
      <directionalLight position={[3, 4, 3]} intensity={1.1} color="#fef3c7" />
      <pointLight ref={lightRef} position={[0, 0.3, 1.8]} intensity={2.6} distance={6} />

      {/* Outer Highway Orbital Ring + Flowing Vehicle Nodes */}
      <group ref={outerRingGroupRef} rotation={[1.08, 0.2, 0]}>
        <mesh>
          <torusGeometry args={[0.92, 0.026, 12, 64]} />
          <meshStandardMaterial
            ref={outerMatRef}
            color={colorHex}
            emissive={colorHex}
            emissiveIntensity={0.85}
            roughness={0.2}
            metalness={0.65}
          />
        </mesh>
        {outerBeads.map((pos, idx) => (
          <mesh key={idx} position={pos}>
            <sphereGeometry args={[0.042, 10, 10]} />
            <meshBasicMaterial color="#fffbeb" />
          </mesh>
        ))}
      </group>

      {/* Mid Arterial / Diversion Orbital Ring */}
      <group ref={midRingGroupRef} rotation={[0.95, 0.42, 0.3]}>
        <mesh>
          <torusGeometry args={[0.68, 0.022, 12, 56]} />
          <meshStandardMaterial
            ref={midMatRef}
            color={hasDiversions ? '#38bdf8' : colorHex}
            emissive={hasDiversions ? '#38bdf8' : colorHex}
            emissiveIntensity={0.95}
            roughness={0.2}
            metalness={0.6}
          />
        </mesh>
        {midBeads.map((pos, idx) => (
          <mesh key={idx} position={pos}>
            <sphereGeometry args={[0.032, 8, 8]} />
            <meshBasicMaterial color={hasDiversions ? '#bae6fd' : '#fde68a'} />
          </mesh>
        ))}
      </group>

      {/* Inner Fast-Flow Ring */}
      <group ref={innerRingGroupRef} rotation={[-0.68, 0.35, 0]}>
        <mesh>
          <torusGeometry args={[0.45, 0.016, 10, 48]} />
          <meshBasicMaterial color={colorHex} transparent opacity={0.7} />
        </mesh>
      </group>

      {/* Central Velocity Wireframe Core */}
      <mesh ref={coreRef}>
        <icosahedronGeometry args={[0.24, 1]} />
        <meshStandardMaterial
          ref={coreMatRef}
          color={colorHex}
          emissive={colorHex}
          emissiveIntensity={1.1}
          wireframe
        />
      </mesh>
    </group>
  );
}

interface TrafficCore3DProps {
  summary?: TrafficSummary;
  demandMultiplier: number;
}

export function TrafficCore3D({ summary, demandMultiplier }: TrafficCore3DProps) {
  const activeCityName = useCommandStore(
    (s) => s.cities.find((c) => c.slug === s.activeCitySlug)?.name ?? 'Şehir',
  );
  const avgSpeed = summary?.avg_speed_kmh ?? 42.5;
  const baselineSpeed = summary?.baseline_avg_speed_kmh ?? 48.0;
  const congestionIdx = summary?.congestion_index ?? 38;
  const activeIncidents = summary?.active_incidents_count ?? 0;
  const divertedVph = summary?.diverted_vehicles_vph ?? 0;
  const speedDelta = avgSpeed - baselineSpeed;

  const colorHex = getCongestionColorHex(congestionIdx);

  return (
    <div className="hud-card hud-grid-bg relative overflow-hidden rounded-xl p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-amber-300/90">
            <Gauge className="h-3 w-3 text-amber-400" />
            3B Trafik Hız & Yoğunluk Çekirdeği
          </div>
          <div className="mt-0.5 truncate text-xs font-semibold text-slate-100">
            {activeIncidents > 0
              ? `${activeIncidents} Aktif Yol Olayı • Yönlendirme Devrede`
              : `${activeCityName} Pilot Koridor Akış Dengesi`}
          </div>
        </div>

        <span
          className="shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[11px] font-bold tabular-nums"
          style={{
            borderColor: `${colorHex}55`,
            backgroundColor: `${colorHex}1c`,
            color: colorHex,
          }}
        >
          %{Math.round(congestionIdx)}
        </span>
      </div>

      {/* 3D R3F Shared View + Live Velocity Telemetry */}
      <div className="mt-1.5 grid grid-cols-[124px_1fr] items-center gap-3">
        <div className="relative h-[132px] w-[124px] cursor-grab active:cursor-grabbing">
          <LocalSceneCanvas className="h-full w-full">
            <PerspectiveCamera makeDefault position={[0, 0.25, 2.75]} fov={38} />
            <TrafficOrbitalScene
              avgSpeedKmh={avgSpeed}
              congestionIndex={congestionIdx}
              colorHex={colorHex}
              hasDiversions={divertedVph > 0}
            />
            <OrbitControls
              enableZoom={false}
              enablePan={false}
              autoRotate
              autoRotateSpeed={0.9}
            />
          </LocalSceneCanvas>
        </div>

        <div className="space-y-2 pr-0.5">
          <div>
            <div className="flex items-baseline gap-1.5">
              <span
                className="font-mono text-2xl font-bold leading-none tabular-nums"
                style={{ color: colorHex }}
              >
                {avgSpeed.toFixed(1)}
              </span>
              <span className="text-[11px] font-medium text-slate-400">km/s</span>
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-[10px]">
              <span className="text-slate-400">Baz: {baselineSpeed.toFixed(1)} km/s</span>
              <span
                className="font-mono font-semibold tabular-nums"
                style={{ color: speedDelta < -1 ? '#f87171' : '#34d399' }}
              >
                ({speedDelta >= 0 ? '+' : ''}
                {speedDelta.toFixed(1)})
              </span>
            </div>
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${Math.max(4, Math.min(100, congestionIdx))}%`,
                background: `linear-gradient(90deg, ${colorHex}88, ${colorHex})`,
                boxShadow: `0 0 12px ${colorHex}`,
              }}
            />
          </div>

          <div className="grid grid-cols-2 gap-1.5 text-[10px]">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Talep Yükü</div>
              <div className="font-mono font-semibold text-amber-300 tabular-nums">
                %{Math.round(demandMultiplier * 100)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Yönlendirilen</div>
              <div className="font-mono font-semibold text-sky-300 tabular-nums">
                {formatNumber(divertedVph)}
                <span className="ml-0.5 text-[9px] text-slate-400">vph</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
