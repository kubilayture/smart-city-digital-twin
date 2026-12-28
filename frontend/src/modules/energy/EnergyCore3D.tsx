import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { OrbitControls, PerspectiveCamera } from '@react-three/drei';
import { LocalSceneCanvas } from '../../components/three/LocalSceneCanvas';
import * as THREE from 'three';
import { Zap } from 'lucide-react';
import { formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { getUtilizationColorHex } from './utils';
import type { EnergySummary } from './types';

interface TransformerPlasmaSceneProps {
  utilizationPct: number;
  colorHex: string;
  hasBlackout: boolean;
  hasActiveTransfers: boolean;
}

function TransformerPlasmaScene({
  utilizationPct,
  colorHex,
  hasBlackout,
  hasActiveTransfers,
}: TransformerPlasmaSceneProps) {
  const coilARef = useRef<THREE.Group>(null);
  const coilBRef = useRef<THREE.Group>(null);
  const coilCRef = useRef<THREE.Group>(null);
  const coreRef = useRef<THREE.Mesh>(null);
  const innerPlasmaRef = useRef<THREE.Mesh>(null);
  const coilAMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const coilBMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const coreMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const lightRef = useRef<THREE.PointLight>(null);

  const targetColor = useMemo(() => new THREE.Color(colorHex), [colorHex]);
  const transferColor = useMemo(() => new THREE.Color('#22d3ee'), []);

  // Orbiting magnetic flux sparks around primary coil
  const fluxSparks = useMemo(
    () =>
      Array.from({ length: 8 }, (_, idx) => {
        const a = (idx / 8) * Math.PI * 2;
        return [Math.cos(a) * 0.88, Math.sin(a) * 0.88, 0] as [number, number, number];
      }),
    [],
  );

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const loadIntensity = Math.max(0.45, Math.min(2.8, utilizationPct / 45));
    const faultJitter = hasBlackout ? 1 + Math.sin(t * 14) * 0.08 : 1 + Math.sin(t * 3.5) * 0.04;

    if (coilARef.current) {
      coilARef.current.rotation.z += delta * 0.9 * loadIntensity;
      coilARef.current.rotation.x = 1.15 + Math.sin(t * 0.8) * 0.12;
    }

    if (coilBRef.current) {
      coilBRef.current.rotation.z -= delta * 1.15 * loadIntensity;
      coilBRef.current.rotation.y = 0.65 + Math.cos(t * 0.7) * 0.14;
    }

    if (coilCRef.current) {
      coilCRef.current.rotation.y += delta * 1.35 * loadIntensity;
      coilCRef.current.rotation.x = -0.82;
    }

    if (coreRef.current) {
      coreRef.current.rotation.y -= delta * 0.75 * loadIntensity;
      coreRef.current.rotation.z += delta * 0.35;
      coreRef.current.scale.setScalar(faultJitter);
    }

    if (innerPlasmaRef.current) {
      const innerPulse = 0.88 + Math.sin(t * (hasBlackout ? 10 : 4.2)) * 0.14;
      innerPlasmaRef.current.scale.setScalar(innerPulse);
    }

    const lerpStep = Math.min(1, delta * 4.5);
    if (coilAMatRef.current) {
      coilAMatRef.current.color.lerp(targetColor, lerpStep);
      coilAMatRef.current.emissive.lerp(targetColor, lerpStep);
    }
    if (coilBMatRef.current) {
      const secondColor = hasActiveTransfers ? transferColor : targetColor;
      coilBMatRef.current.color.lerp(secondColor, lerpStep);
      coilBMatRef.current.emissive.lerp(secondColor, lerpStep);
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
      <ambientLight intensity={0.42} />
      <directionalLight position={[3, 4, 3]} intensity={1.15} color="#f3e8ff" />
      <pointLight ref={lightRef} position={[0, 0.25, 1.8]} intensity={2.8} distance={6.5} />

      {/* Outer High-Voltage Magnetic Field Coil */}
      <group ref={coilARef} rotation={[1.15, 0.18, 0]}>
        <mesh>
          <torusGeometry args={[0.88, 0.026, 14, 64]} />
          <meshStandardMaterial
            ref={coilAMatRef}
            color={colorHex}
            emissive={colorHex}
            emissiveIntensity={0.95}
            roughness={0.18}
            metalness={0.7}
          />
        </mesh>
        {fluxSparks.map((pos, idx) => (
          <mesh key={idx} position={pos}>
            <octahedronGeometry args={[0.044, 0]} />
            <meshBasicMaterial color={hasBlackout ? '#fecaca' : '#f3e8ff'} />
          </mesh>
        ))}
      </group>

      {/* Secondary Backup-Transfer / Flux Coil */}
      <group ref={coilBRef} rotation={[0.78, 0.65, 0.3]}>
        <mesh>
          <torusGeometry args={[0.68, 0.022, 12, 56]} />
          <meshStandardMaterial
            ref={coilBMatRef}
            color={hasActiveTransfers ? '#22d3ee' : colorHex}
            emissive={hasActiveTransfers ? '#22d3ee' : colorHex}
            emissiveIntensity={1.05}
            roughness={0.2}
            metalness={0.65}
          />
        </mesh>
      </group>

      {/* Inner Induction Ring */}
      <group ref={coilCRef} rotation={[-0.82, 0.25, 0]}>
        <mesh>
          <torusGeometry args={[0.48, 0.016, 10, 48]} />
          <meshBasicMaterial
            color={hasActiveTransfers ? '#67e8f9' : colorHex}
            transparent
            opacity={0.78}
          />
        </mesh>
      </group>

      {/* Outer Transformer Wireframe Containment Shell */}
      <mesh ref={coreRef}>
        <octahedronGeometry args={[0.31, 1]} />
        <meshStandardMaterial
          ref={coreMatRef}
          color={colorHex}
          emissive={colorHex}
          emissiveIntensity={1.15}
          wireframe
        />
      </mesh>

      {/* Inner Glowing Plasma Core */}
      <mesh ref={innerPlasmaRef}>
        <sphereGeometry args={[0.17, 20, 20]} />
        <meshBasicMaterial color={hasBlackout ? '#fca5a5' : '#e9d5ff'} />
      </mesh>
    </group>
  );
}

interface EnergyCore3DProps {
  summary?: EnergySummary;
  loadMultiplier: number;
  autoLoadTransfer: boolean;
}

export function EnergyCore3D({
  summary,
  loadMultiplier,
  autoLoadTransfer,
}: EnergyCore3DProps) {
  const activeCityName = useCommandStore(
    (s) => s.cities.find((c) => c.slug === s.activeCitySlug)?.name ?? 'Şehir',
  );
  const totalLoadMw = summary?.total_load_mw ?? 0;
  const totalCapMw = summary?.total_capacity_mw ?? 0;
  const avgUtil = summary?.avg_utilization_pct ?? 68;
  const faultedCount = summary?.faulted_count ?? 0;
  const blackoutCount = summary?.blackout_neighborhoods_count ?? 0;
  const transfersCount = summary?.active_transfers_count ?? 0;

  const hasBlackout = faultedCount > 0 || blackoutCount > 0;
  const colorHex = getUtilizationColorHex(avgUtil, hasBlackout);

  return (
    <div className="hud-card hud-grid-bg relative overflow-hidden rounded-xl p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-purple-300/90">
            <Zap className="h-3 w-3 text-purple-400" />
            3B Enerji / Trafo Plazma Çekirdeği
          </div>
          <div className="mt-0.5 truncate text-xs font-semibold text-slate-100">
            {hasBlackout
              ? `${faultedCount} Trafo Arızası • ${transfersCount} Yedek Aktarım`
              : transfersCount > 0
                ? `${transfersCount} Aktif Yedek Fider Transferi`
                : `${activeCityName} 154 kV / 34.5 kV Şebeke Dengesi`}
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
          %{Math.round(avgUtil)}
        </span>
      </div>

      {/* 3D R3F Shared View + Live Grid Load Telemetry */}
      <div className="mt-1.5 grid grid-cols-[124px_1fr] items-center gap-3">
        <div className="relative h-[132px] w-[124px] cursor-grab active:cursor-grabbing">
          <LocalSceneCanvas className="h-full w-full">
            <PerspectiveCamera makeDefault position={[0, 0.2, 2.7]} fov={38} />
            <TransformerPlasmaScene
              utilizationPct={avgUtil}
              colorHex={colorHex}
              hasBlackout={hasBlackout}
              hasActiveTransfers={transfersCount > 0}
            />
            <OrbitControls
              enableZoom={false}
              enablePan={false}
              autoRotate
              autoRotateSpeed={1.0}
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
                {formatNumber(totalLoadMw, 0)}
              </span>
              <span className="text-[11px] font-medium text-slate-400">MW</span>
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-[10px]">
              <span className="text-slate-400">
                Kapasite: {formatNumber(totalCapMw, 0)} MW
              </span>
            </div>
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${Math.max(4, Math.min(100, avgUtil))}%`,
                background: `linear-gradient(90deg, ${colorHex}88, ${colorHex})`,
                boxShadow: `0 0 12px ${colorHex}`,
              }}
            />
          </div>

          <div className="grid grid-cols-2 gap-1.5 text-[10px]">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Pik Çarpan</div>
              <div className="font-mono font-semibold text-purple-300 tabular-nums">
                %{Math.round(loadMultiplier * 100)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Yedek Ring</div>
              <div
                className="font-mono font-semibold tabular-nums"
                style={{ color: autoLoadTransfer ? '#22d3ee' : '#94a3b8' }}
              >
                {autoLoadTransfer ? 'OTOMATİK' : 'KAPALI'}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
