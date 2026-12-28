import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { OrbitControls, PerspectiveCamera } from '@react-three/drei';
import { LocalSceneCanvas } from '../../components/three/LocalSceneCanvas';
import * as THREE from 'three';
import { HeartPulse } from 'lucide-react';
import { formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { getErOccupancyColorHex, safeFixed, safeNum } from './utils';
import type { HealthSummary } from './types';

interface HealthPulseSceneProps {
  erOccupancyPct: number;
  colorHex: string;
  hasDiversions: boolean;
}

function HealthPulseScene({
  erOccupancyPct,
  colorHex,
  hasDiversions,
}: HealthPulseSceneProps) {
  const outerRingRef = useRef<THREE.Group>(null);
  const midRingRef = useRef<THREE.Group>(null);
  const crossGroupRef = useRef<THREE.Group>(null);
  const innerCoreRef = useRef<THREE.Mesh>(null);
  const outerMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const midMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const crossVMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const crossHMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const lightRef = useRef<THREE.PointLight>(null);

  const targetColor = useMemo(() => new THREE.Color(colorHex), [colorHex]);
  const accentColor = useMemo(() => new THREE.Color('#06b6d4'), []);

  const ringNodes = useMemo(
    () =>
      Array.from({ length: 6 }, (_, idx) => {
        const a = (idx / 6) * Math.PI * 2;
        return [Math.cos(a) * 0.86, Math.sin(a) * 0.86, 0] as [number, number, number];
      }),
    [],
  );

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    // Realistic ECG lub-dub pulse cadence scaled by ER stress
    const bpmScale = hasDiversions
      ? 2.15
      : Math.max(1.0, Math.min(1.9, erOccupancyPct / 58));
    const phase = (t * bpmScale) % 1;
    const lub = Math.exp(-Math.pow((phase - 0.16) / 0.055, 2));
    const dub = 0.65 * Math.exp(-Math.pow((phase - 0.34) / 0.065, 2));
    const beat = lub + dub;

    if (outerRingRef.current) {
      outerRingRef.current.rotation.z += delta * (0.45 * bpmScale);
      outerRingRef.current.rotation.x = 1.08 + Math.sin(t * 0.7) * 0.1;
      outerRingRef.current.scale.setScalar(1 + beat * 0.09);
    }

    if (midRingRef.current) {
      midRingRef.current.rotation.z -= delta * (0.65 * bpmScale);
      midRingRef.current.rotation.y = 0.55 + Math.cos(t * 0.8) * 0.12;
      midRingRef.current.scale.setScalar(1 + beat * 0.12);
    }

    if (crossGroupRef.current) {
      crossGroupRef.current.rotation.y += delta * 0.7;
      crossGroupRef.current.scale.setScalar(1 + beat * 0.14);
    }

    if (innerCoreRef.current) {
      innerCoreRef.current.scale.setScalar(0.92 + beat * 0.2);
    }

    const lerpStep = Math.min(1, delta * 4.5);
    if (outerMatRef.current) {
      outerMatRef.current.color.lerp(targetColor, lerpStep);
      outerMatRef.current.emissive.lerp(targetColor, lerpStep);
      outerMatRef.current.emissiveIntensity = 0.85 + beat * 0.85;
    }
    if (midMatRef.current) {
      const ringColor = hasDiversions ? targetColor : accentColor;
      midMatRef.current.color.lerp(ringColor, lerpStep);
      midMatRef.current.emissive.lerp(ringColor, lerpStep);
      midMatRef.current.emissiveIntensity = 0.8 + beat * 0.75;
    }
    if (crossVMatRef.current) {
      crossVMatRef.current.color.lerp(targetColor, lerpStep);
      crossVMatRef.current.emissive.lerp(targetColor, lerpStep);
    }
    if (crossHMatRef.current) {
      crossHMatRef.current.color.lerp(targetColor, lerpStep);
      crossHMatRef.current.emissive.lerp(targetColor, lerpStep);
    }
    if (lightRef.current) {
      lightRef.current.color.lerp(targetColor, lerpStep);
      lightRef.current.intensity = 2.2 + beat * 1.6;
    }
  });

  return (
    <group position={[0, 0, 0]}>
      <ambientLight intensity={0.44} />
      <directionalLight position={[3, 4, 3]} intensity={1.1} color="#d1fae5" />
      <pointLight ref={lightRef} position={[0, 0.2, 1.9]} intensity={2.6} distance={6.5} />

      {/* Outer Heartbeat Telemetry Ring */}
      <group ref={outerRingRef} rotation={[1.08, 0.15, 0]}>
        <mesh>
          <torusGeometry args={[0.86, 0.026, 14, 64]} />
          <meshStandardMaterial
            ref={outerMatRef}
            color={colorHex}
            emissive={colorHex}
            emissiveIntensity={0.95}
            roughness={0.2}
            metalness={0.68}
          />
        </mesh>
        {ringNodes.map((pos, idx) => (
          <mesh key={idx} position={pos}>
            <sphereGeometry args={[0.04, 12, 12]} />
            <meshBasicMaterial color={hasDiversions ? '#fecaca' : '#a7f3d0'} />
          </mesh>
        ))}
      </group>

      {/* Secondary Isochrone / Dispatch Pulse Ring */}
      <group ref={midRingRef} rotation={[0.72, 0.55, 0.25]}>
        <mesh>
          <torusGeometry args={[0.64, 0.022, 12, 56]} />
          <meshStandardMaterial
            ref={midMatRef}
            color={hasDiversions ? colorHex : '#06b6d4'}
            emissive={hasDiversions ? colorHex : '#06b6d4'}
            emissiveIntensity={0.95}
            roughness={0.2}
            metalness={0.6}
          />
        </mesh>
      </group>

      {/* Holographic 3D Medical Cross */}
      <group ref={crossGroupRef}>
        <mesh>
          <boxGeometry args={[0.17, 0.56, 0.14]} />
          <meshStandardMaterial
            ref={crossVMatRef}
            color={colorHex}
            emissive={colorHex}
            emissiveIntensity={1.05}
            roughness={0.22}
            metalness={0.55}
          />
        </mesh>
        <mesh>
          <boxGeometry args={[0.56, 0.17, 0.14]} />
          <meshStandardMaterial
            ref={crossHMatRef}
            color={colorHex}
            emissive={colorHex}
            emissiveIntensity={1.05}
            roughness={0.22}
            metalness={0.55}
          />
        </mesh>
        <mesh ref={innerCoreRef}>
          <sphereGeometry args={[0.14, 18, 18]} />
          <meshBasicMaterial color={hasDiversions ? '#fecaca' : '#d1fae5'} />
        </mesh>
      </group>
    </group>
  );
}

interface HealthCore3DProps {
  summary?: HealthSummary;
  trafficSpeedFactor?: number;
}

export function HealthCore3D({ summary, trafficSpeedFactor }: HealthCore3DProps) {
  const activeCityName = useCommandStore(
    (s) => s.cities.find((c) => c.slug === s.activeCitySlug)?.name ?? 'Şehir',
  );
  const avgEr = safeNum(summary?.avg_er_occupancy_pct, 0);
  const avgIcu = safeNum(summary?.avg_icu_occupancy_pct, 0);
  const freeErBeds = safeNum(summary?.free_er_beds, 0);
  const totalErBeds = safeNum(summary?.total_er_beds, 0);
  const divertingCount = safeNum(summary?.diverting_hospitals_count, 0);
  const activeDiversions = safeNum(summary?.active_diversions_count, 0);
  const avgEta = safeNum(summary?.avg_ambulance_eta_min, 0);
  const speedFactor = safeNum(trafficSpeedFactor, 1);

  const hasDiversions = divertingCount > 0 || activeDiversions > 0;
  const colorHex = getErOccupancyColorHex(avgEr, hasDiversions);

  return (
    <div className="hud-card hud-grid-bg relative overflow-hidden rounded-xl p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-emerald-300/90">
            <HeartPulse className="h-3 w-3 text-emerald-400" />
            3B Sağlık / Acil Nabız Çekirdeği
          </div>
          <div className="mt-0.5 truncate text-xs font-semibold text-slate-100">
            {hasDiversions
              ? `${divertingCount} Hastane Sevk • ${activeDiversions} Aktif Sevk Arkı`
              : `${activeCityName} 112 & Acil Servis Kapasite Nabzı`}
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
          %{Math.round(avgEr)}
        </span>
      </div>

      {/* 3D R3F Shared View + Live ER Telemetry */}
      <div className="mt-1.5 grid grid-cols-[124px_1fr] items-center gap-3">
        <div className="relative h-[132px] w-[124px] cursor-grab active:cursor-grabbing">
          <LocalSceneCanvas className="h-full w-full">
            <PerspectiveCamera makeDefault position={[0, 0.18, 2.7]} fov={38} />
            <HealthPulseScene
              erOccupancyPct={avgEr}
              colorHex={colorHex}
              hasDiversions={hasDiversions}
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
                %{safeFixed(avgEr, 1)}
              </span>
              <span className="text-[11px] font-medium text-slate-400">Acil</span>
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-[10px] text-slate-400">
              <span>
                Boş Acil: <strong className="font-mono text-emerald-300">{formatNumber(freeErBeds)}</strong> / {formatNumber(totalErBeds)}
              </span>
            </div>
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${Math.max(4, Math.min(100, avgEr))}%`,
                background: `linear-gradient(90deg, ${colorHex}88, ${colorHex})`,
                boxShadow: `0 0 12px ${colorHex}`,
              }}
            />
          </div>

          <div className="grid grid-cols-2 gap-1.5 text-[10px]">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Yoğun Bakım</div>
              <div className="font-mono font-semibold text-cyan-300 tabular-nums">
                %{safeFixed(avgIcu, 1)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">112 / Trafik</div>
              <div className="font-mono font-semibold text-emerald-300 tabular-nums">
                {safeFixed(avgEta, 1)} dk • {safeFixed(speedFactor, 2)}x
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
