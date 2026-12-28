import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { OrbitControls, PerspectiveCamera } from '@react-three/drei';
import { LocalSceneCanvas } from '../../components/three/LocalSceneCanvas';
import * as THREE from 'three';
import { GraduationCap } from 'lucide-react';
import { formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import {
  getClassSizeColorHex,
  RUSH_HOUR_META,
  safeFixed,
  safeNum,
} from './utils';
import type { EducationSummary, RushHourMode } from './types';

interface EducationCrystalSceneProps {
  avgClassSize: number;
  placedCount: number;
  rushHourMode: RushHourMode;
  primaryColorHex: string;
}

function EducationCrystalScene({
  avgClassSize,
  placedCount,
  rushHourMode,
  primaryColorHex,
}: EducationCrystalSceneProps) {
  const crystalGroupRef = useRef<THREE.Group>(null);
  const outerRingRef = useRef<THREE.Group>(null);
  const innerRingRef = useRef<THREE.Group>(null);
  const crystalMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const outerRingMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const innerRingMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const lightRef = useRef<THREE.PointLight>(null);

  const isRushHour = rushHourMode !== 'normal';
  const hasPlaced = placedCount > 0;

  const crystalTargetColor = useMemo(
    () => new THREE.Color(hasPlaced ? '#10b981' : primaryColorHex),
    [hasPlaced, primaryColorHex],
  );
  const outerRingColor = useMemo(
    () => new THREE.Color(isRushHour ? '#f59e0b' : '#6366f1'),
    [isRushHour],
  );
  const innerRingColor = useMemo(
    () => new THREE.Color(hasPlaced ? '#34d399' : '#8b5cf6'),
    [hasPlaced],
  );

  const orbitNodes = useMemo(
    () =>
      Array.from({ length: 6 }, (_, idx) => {
        const a = (idx / 6) * Math.PI * 2;
        return [Math.cos(a) * 0.9, Math.sin(a) * 0.9, 0] as [number, number, number];
      }),
    [],
  );

  const innerOrbitNodes = useMemo(
    () =>
      Array.from({ length: 4 }, (_, idx) => {
        const a = (idx / 4) * Math.PI * 2;
        return [Math.cos(a) * 0.66, Math.sin(a) * 0.66, 0] as [number, number, number];
      }),
    [],
  );

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const speedFactor = isRushHour
      ? 1.75
      : Math.max(0.85, Math.min(1.5, avgClassSize / 28));
    const breath = 0.5 + 0.5 * Math.sin(t * (isRushHour ? 3.4 : 2.1));

    if (crystalGroupRef.current) {
      crystalGroupRef.current.rotation.y += delta * (0.65 * speedFactor);
      crystalGroupRef.current.rotation.x = Math.sin(t * 0.6) * 0.16;
      crystalGroupRef.current.position.y = Math.sin(t * 1.4) * 0.05;
      crystalGroupRef.current.scale.setScalar(0.95 + breath * 0.09);
    }

    if (outerRingRef.current) {
      outerRingRef.current.rotation.z += delta * (0.48 * speedFactor);
      outerRingRef.current.rotation.x = 1.12 + Math.sin(t * 0.5) * 0.1;
    }

    if (innerRingRef.current) {
      innerRingRef.current.rotation.z -= delta * (0.72 * speedFactor);
      innerRingRef.current.rotation.y = 0.62 + Math.cos(t * 0.65) * 0.14;
    }

    const lerpStep = Math.min(1, delta * 4.5);
    if (crystalMatRef.current) {
      crystalMatRef.current.color.lerp(crystalTargetColor, lerpStep);
      crystalMatRef.current.emissive.lerp(crystalTargetColor, lerpStep);
      crystalMatRef.current.emissiveIntensity = 0.72 + breath * 0.55;
    }
    if (outerRingMatRef.current) {
      outerRingMatRef.current.color.lerp(outerRingColor, lerpStep);
      outerRingMatRef.current.emissive.lerp(outerRingColor, lerpStep);
      outerRingMatRef.current.emissiveIntensity = isRushHour ? 1.1 + breath * 0.6 : 0.85;
    }
    if (innerRingMatRef.current) {
      innerRingMatRef.current.color.lerp(innerRingColor, lerpStep);
      innerRingMatRef.current.emissive.lerp(innerRingColor, lerpStep);
      innerRingMatRef.current.emissiveIntensity = hasPlaced ? 1.05 + breath * 0.5 : 0.8;
    }
    if (lightRef.current) {
      lightRef.current.color.lerp(crystalTargetColor, lerpStep);
      lightRef.current.intensity = 2.2 + breath * 1.1;
    }
  });

  return (
    <group position={[0, 0, 0]}>
      <ambientLight intensity={0.46} />
      <directionalLight position={[3, 4, 3]} intensity={1.15} color="#e0e7ff" />
      <pointLight ref={lightRef} position={[0, 0.2, 2.0]} intensity={2.6} distance={6.5} />

      {/* Outer Orbital Knowledge Ring */}
      <group ref={outerRingRef} rotation={[1.12, 0.2, 0]}>
        <mesh>
          <torusGeometry args={[0.9, 0.024, 14, 64]} />
          <meshStandardMaterial
            ref={outerRingMatRef}
            color={isRushHour ? '#f59e0b' : '#6366f1'}
            emissive={isRushHour ? '#f59e0b' : '#6366f1'}
            emissiveIntensity={0.95}
            roughness={0.2}
            metalness={0.7}
          />
        </mesh>
        {orbitNodes.map((pos, idx) => (
          <mesh key={idx} position={pos}>
            <sphereGeometry args={[0.038, 12, 12]} />
            <meshBasicMaterial color={isRushHour ? '#fde68a' : '#c7d2fe'} />
          </mesh>
        ))}
      </group>

      {/* Inner Campus / Expansion Orbital Ring */}
      <group ref={innerRingRef} rotation={[0.7, 0.62, 0.22]}>
        <mesh>
          <torusGeometry args={[0.66, 0.02, 12, 56]} />
          <meshStandardMaterial
            ref={innerRingMatRef}
            color={hasPlaced ? '#34d399' : '#8b5cf6'}
            emissive={hasPlaced ? '#34d399' : '#8b5cf6'}
            emissiveIntensity={0.9}
            roughness={0.22}
            metalness={0.62}
          />
        </mesh>
        {innerOrbitNodes.map((pos, idx) => (
          <mesh key={idx} position={pos}>
            <octahedronGeometry args={[0.044, 0]} />
            <meshBasicMaterial color={hasPlaced ? '#a7f3d0' : '#ddd6fe'} />
          </mesh>
        ))}
      </group>

      {/* Holographic Geometric Knowledge Crystal */}
      <group ref={crystalGroupRef}>
        <mesh>
          <octahedronGeometry args={[0.38, 0]} />
          <meshStandardMaterial
            ref={crystalMatRef}
            color={hasPlaced ? '#10b981' : primaryColorHex}
            emissive={hasPlaced ? '#10b981' : primaryColorHex}
            emissiveIntensity={0.9}
            roughness={0.18}
            metalness={0.72}
          />
        </mesh>
        <mesh scale={1.18}>
          <icosahedronGeometry args={[0.38, 0]} />
          <meshBasicMaterial
            color={hasPlaced ? '#6ee7b7' : '#a5b4fc'}
            wireframe
            transparent
            opacity={0.42}
          />
        </mesh>
      </group>
    </group>
  );
}

interface EducationCore3DProps {
  summary?: EducationSummary;
  rushHourMode?: RushHourMode;
}

export function EducationCore3D({
  summary,
  rushHourMode = 'normal',
}: EducationCore3DProps) {
  const activeCityName = useCommandStore(
    (s) => s.cities.find((c) => c.slug === s.activeCitySlug)?.name ?? 'Şehir',
  );
  const avgClassSize = safeNum(summary?.avg_students_per_classroom, 0);
  const overloadedCount = safeNum(summary?.overloaded_schools_count, 0);
  const placedCount = safeNum(summary?.placed_facilities_count, 0);
  const relievedStudents = safeNum(summary?.total_relieved_students, 0);
  const activeShuttles = safeNum(summary?.active_shuttle_buses, 0);
  const totalEnrolled = safeNum(summary?.total_enrolled_students, 0);

  const colorHex = getClassSizeColorHex(avgClassSize, placedCount);
  const rushMeta = RUSH_HOUR_META[rushHourMode] ?? RUSH_HOUR_META.normal;
  const classLoadPct = Math.max(6, Math.min(100, (avgClassSize / 42) * 100));

  return (
    <div className="hud-card hud-grid-bg relative overflow-hidden rounded-xl p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-indigo-300/90">
            <GraduationCap className="h-3.5 w-3.5 text-indigo-400" />
            3B Eğitim & Kampüs Çekirdeği
          </div>
          <div className="mt-0.5 truncate text-xs font-semibold text-slate-100">
            {placedCount > 0
              ? `${placedCount} Yeni Tesis • ${formatNumber(relievedStudents)} Rahatlayan Öğrenci`
              : rushHourMode !== 'normal'
                ? `${rushMeta.label} • ${formatNumber(activeShuttles)} Okul Servisi`
                : `${activeCityName} Okul Kapasitesi & Erişilebilirlik İkizi`}
          </div>
        </div>

        <span
          className="shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10.5px] font-bold tabular-nums"
          style={{
            borderColor: `${colorHex}55`,
            backgroundColor: `${colorHex}1c`,
            color: colorHex,
          }}
        >
          {safeFixed(avgClassSize, 1)}/snf
        </span>
      </div>

      {/* 3D R3F Shared View + Live Education Telemetry */}
      <div className="mt-1.5 grid grid-cols-[124px_1fr] items-center gap-3">
        <div className="relative h-[132px] w-[124px] cursor-grab active:cursor-grabbing">
          <LocalSceneCanvas className="h-full w-full">
            <PerspectiveCamera makeDefault position={[0, 0.16, 2.75]} fov={38} />
            <EducationCrystalScene
              avgClassSize={avgClassSize}
              placedCount={placedCount}
              rushHourMode={rushHourMode}
              primaryColorHex={colorHex}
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
                {safeFixed(avgClassSize, 1)}
              </span>
              <span className="text-[11px] font-medium text-slate-400">öğr/derslik</span>
            </div>
            <div className="mt-1 text-[10px] text-slate-400">
              Kayıtlı:{' '}
              <strong className="font-mono text-indigo-200">
                {formatNumber(totalEnrolled)}
              </strong>{' '}
              öğrenci
            </div>
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${classLoadPct}%`,
                background: `linear-gradient(90deg, ${colorHex}88, ${colorHex})`,
                boxShadow: `0 0 12px ${colorHex}`,
              }}
            />
          </div>

          <div className="grid grid-cols-2 gap-1.5 text-[10px]">
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Aşırı Yoğun</div>
              <div
                className="font-mono font-semibold tabular-nums"
                style={{ color: overloadedCount > 0 ? '#fb7185' : '#34d399' }}
              >
                {formatNumber(overloadedCount)} okul
              </div>
            </div>
            <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 px-2 py-1">
              <div className="text-slate-400">Servis Modu</div>
              <div
                className="truncate font-mono font-semibold"
                style={{ color: rushMeta.hex }}
              >
                {rushMeta.shortLabel}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
