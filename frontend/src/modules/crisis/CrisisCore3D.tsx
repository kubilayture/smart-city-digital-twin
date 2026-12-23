import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import { OrbitControls, PerspectiveCamera } from '@react-three/drei';
import { LocalSceneCanvas } from '../../components/three/LocalSceneCanvas';
import * as THREE from 'three';
import { ShieldAlert } from 'lucide-react';
import { cn } from '../../lib/utils';
import type { DomainKey } from '../../types';
import type { CascadeStatusResponse, DomainImpact } from './types';
import {
  CRISIS_DOMAIN_META,
  CRISIS_DOMAIN_ORDER,
  getCrisisRiskMeta,
  getRiskScoreColorHex,
  safeNum,
} from './utils';

interface RingConfig {
  domain: DomainKey;
  radius: number;
  tube: number;
  tiltX: number;
  tiltY: number;
  speed: number;
  direction: 1 | -1;
}

const ORBITAL_RINGS: RingConfig[] = [
  { domain: 'water', radius: 0.52, tube: 0.018, tiltX: 1.15, tiltY: 0.25, speed: 0.65, direction: 1 },
  { domain: 'traffic', radius: 0.66, tube: 0.019, tiltX: 0.72, tiltY: -0.58, speed: 0.54, direction: -1 },
  { domain: 'energy', radius: 0.8, tube: 0.021, tiltX: 1.38, tiltY: 0.62, speed: 0.48, direction: 1 },
  { domain: 'health', radius: 0.94, tube: 0.02, tiltX: 0.45, tiltY: 0.92, speed: 0.4, direction: -1 },
  { domain: 'education', radius: 1.07, tube: 0.018, tiltX: 1.02, tiltY: -0.82, speed: 0.34, direction: 1 },
];

function getRingTargetHex(domain: DomainKey, riskScore: number): string {
  const score = safeNum(riskScore, 0);
  if (score >= 65) return '#f43f5e'; // fierce crimson when critically impacted
  if (score >= 35) return '#f59e0b'; // pulsing amber when elevated/impacted
  // Serene emerald/cyan glow when safe
  return domain === 'water' || domain === 'education' ? '#06b6d4' : '#10b981';
}

interface OrbitalDomainRingProps {
  cfg: RingConfig;
  riskScore: number;
}

function OrbitalDomainRing({ cfg, riskScore }: OrbitalDomainRingProps) {
  const groupRef = useRef<THREE.Group>(null);
  const matRef = useRef<THREE.MeshStandardMaterial>(null);
  const nodeMatRef = useRef<THREE.MeshBasicMaterial>(null);

  const score = safeNum(riskScore, 0);
  const isImpacted = score >= 35;
  const isCritical = score >= 65;

  const targetColor = useMemo(
    () => new THREE.Color(getRingTargetHex(cfg.domain, score)),
    [cfg.domain, score],
  );

  const beadPositions = useMemo(() => {
    const count = 3;
    return Array.from({ length: count }, (_, idx) => {
      const a = (idx / count) * Math.PI * 2;
      return [Math.cos(a) * cfg.radius, Math.sin(a) * cfg.radius, 0] as [number, number, number];
    });
  }, [cfg.radius]);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const urgency = isCritical ? 2.15 : isImpacted ? 1.45 : 0.85;
    const pulse = 0.5 + 0.5 * Math.sin(t * (isCritical ? 5.2 : isImpacted ? 3.4 : 1.7) + cfg.radius * 4);

    if (groupRef.current) {
      groupRef.current.rotation.z += delta * cfg.speed * urgency * cfg.direction;
      groupRef.current.rotation.x = cfg.tiltX + Math.sin(t * 0.55 + cfg.radius) * 0.08;
      groupRef.current.rotation.y = cfg.tiltY + Math.cos(t * 0.45 + cfg.radius) * 0.08;
      const scaleBoost = isCritical ? 1 + pulse * 0.075 : isImpacted ? 1 + pulse * 0.04 : 1;
      groupRef.current.scale.setScalar(scaleBoost);
    }

    const lerpStep = Math.min(1, delta * 4.5);
    if (matRef.current) {
      matRef.current.color.lerp(targetColor, lerpStep);
      matRef.current.emissive.lerp(targetColor, lerpStep);
      matRef.current.emissiveIntensity = isCritical
        ? 1.15 + pulse * 0.95
        : isImpacted
          ? 0.95 + pulse * 0.65
          : 0.65 + pulse * 0.25;
    }
    if (nodeMatRef.current) {
      nodeMatRef.current.color.lerp(targetColor, lerpStep);
    }
  });

  return (
    <group ref={groupRef} rotation={[cfg.tiltX, cfg.tiltY, 0]}>
      <mesh>
        <torusGeometry args={[cfg.radius, cfg.tube, 12, 64]} />
        <meshStandardMaterial
          ref={matRef}
          color={getRingTargetHex(cfg.domain, score)}
          emissive={getRingTargetHex(cfg.domain, score)}
          emissiveIntensity={0.85}
          roughness={0.22}
          metalness={0.68}
        />
      </mesh>
      {beadPositions.map((pos, idx) => (
        <mesh key={idx} position={pos}>
          <sphereGeometry args={[isCritical ? 0.036 : 0.028, 10, 10]} />
          <meshBasicMaterial
            ref={idx === 0 ? nodeMatRef : undefined}
            color={isCritical ? '#fecdd3' : isImpacted ? '#fde68a' : '#a7f3d0'}
          />
        </mesh>
      ))}
    </group>
  );
}

interface CrisisCoreSceneProps {
  overallRisk: number;
  domainImpacts?: Record<DomainKey, DomainImpact>;
}

function CrisisCoreScene({ overallRisk, domainImpacts }: CrisisCoreSceneProps) {
  const coreGroupRef = useRef<THREE.Group>(null);
  const coreMatRef = useRef<THREE.MeshStandardMaterial>(null);
  const shellMatRef = useRef<THREE.MeshBasicMaterial>(null);
  const lightRef = useRef<THREE.PointLight>(null);

  const score = safeNum(overallRisk, 0);
  const coreHex = getRiskScoreColorHex(score);
  const targetCoreColor = useMemo(() => new THREE.Color(coreHex), [coreHex]);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const stress = Math.max(0.2, Math.min(1, score / 100));
    const beat = 0.5 + 0.5 * Math.sin(t * (2.2 + stress * 3.8));

    if (coreGroupRef.current) {
      coreGroupRef.current.rotation.y += delta * (0.55 + stress * 0.9);
      coreGroupRef.current.rotation.x = Math.sin(t * 0.7) * 0.2;
      coreGroupRef.current.scale.setScalar(0.94 + beat * (0.06 + stress * 0.09));
    }

    const lerpStep = Math.min(1, delta * 4.5);
    if (coreMatRef.current) {
      coreMatRef.current.color.lerp(targetCoreColor, lerpStep);
      coreMatRef.current.emissive.lerp(targetCoreColor, lerpStep);
      coreMatRef.current.emissiveIntensity = 0.75 + beat * (0.45 + stress * 0.85);
    }
    if (shellMatRef.current) {
      shellMatRef.current.color.lerp(targetCoreColor, lerpStep);
    }
    if (lightRef.current) {
      lightRef.current.color.lerp(targetCoreColor, lerpStep);
      lightRef.current.intensity = 2.1 + beat * (0.8 + stress * 1.4);
    }
  });

  return (
    <group position={[0, 0, 0]}>
      <ambientLight intensity={0.44} />
      <directionalLight position={[3, 4, 3]} intensity={1.15} color="#f8fafc" />
      <pointLight ref={lightRef} position={[0, 0.25, 2.2]} intensity={2.6} distance={7} />

      {/* 5 Concentric Domain Orbital Rings (Su / Ulaşım / Enerji / Sağlık / Eğitim) */}
      {ORBITAL_RINGS.map((cfg) => (
        <OrbitalDomainRing
          key={cfg.domain}
          cfg={cfg}
          riskScore={safeNum(domainImpacts?.[cfg.domain]?.risk_score, 0)}
        />
      ))}

      {/* Central Holographic City Risk Sphere */}
      <group ref={coreGroupRef}>
        <mesh>
          <icosahedronGeometry args={[0.29, 1]} />
          <meshStandardMaterial
            ref={coreMatRef}
            color={coreHex}
            emissive={coreHex}
            emissiveIntensity={0.95}
            roughness={0.2}
            metalness={0.65}
          />
        </mesh>
        <mesh scale={1.24}>
          <icosahedronGeometry args={[0.29, 0]} />
          <meshBasicMaterial
            ref={shellMatRef}
            color={coreHex}
            wireframe
            transparent
            opacity={0.48}
          />
        </mesh>
      </group>
    </group>
  );
}

interface CrisisCore3DProps {
  status?: CascadeStatusResponse;
}

export function CrisisCore3D({ status }: CrisisCore3DProps) {
  const overallRisk = Math.round(safeNum(status?.overall_risk_score, 0));
  const riskMeta = getCrisisRiskMeta(status?.risk_level);
  const scoreHex = getRiskScoreColorHex(overallRisk);
  const activePreset = status?.active_preset ?? null;
  const domainImpacts = status?.domain_impacts;

  return (
    <div
      className={cn(
        'hud-card hud-grid-bg relative overflow-hidden rounded-xl p-3 transition-all',
        overallRisk >= 65 &&
          'border-rose-400/55 shadow-[0_0_24px_rgba(244,63,94,0.22)]',
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-rose-300/90">
            <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />
            3B Şehir Kriz Risk Çekirdeği
          </div>
          <div className="mt-0.5 truncate text-xs font-semibold text-slate-100">
            {activePreset
              ? activePreset.short_title || activePreset.name
              : '5-Halkalı Çoklu Altyapı Kaskad Monitörü'}
          </div>
        </div>

        <span
          className={cn(
            'shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-bold',
            riskMeta.badgeClass,
          )}
        >
          {riskMeta.shortTag}
        </span>
      </div>

      {/* 3D R3F Shared View + Live 0-100 City Risk Index */}
      <div className="mt-1.5 grid grid-cols-[130px_1fr] items-center gap-2.5">
        <div className="relative h-[138px] w-[130px] cursor-grab active:cursor-grabbing">
          <LocalSceneCanvas className="h-full w-full">
            <PerspectiveCamera makeDefault position={[0, 0.14, 3.05]} fov={38} />
            <CrisisCoreScene
              overallRisk={overallRisk}
              domainImpacts={domainImpacts}
            />
            <OrbitControls
              enableZoom={false}
              enablePan={false}
              autoRotate
              autoRotateSpeed={overallRisk >= 60 ? 1.45 : 0.85}
            />
          </LocalSceneCanvas>
        </div>

        <div className="space-y-2 pr-0.5">
          <div>
            <div className="text-[9.5px] font-medium uppercase tracking-wider text-slate-400">
              Birleşik Risk İndeksi
            </div>
            <div className="mt-0.5 flex items-baseline gap-1.5">
              <span
                className="font-mono text-3xl font-bold leading-none tabular-nums"
                style={{ color: scoreHex }}
              >
                {overallRisk}
              </span>
              <span className="font-mono text-xs text-slate-400">/ 100</span>
            </div>
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-700"
              style={{
                width: `${Math.max(4, Math.min(100, overallRisk))}%`,
                background: `linear-gradient(90deg, ${scoreHex}88, ${scoreHex})`,
                boxShadow: `0 0 12px ${scoreHex}`,
              }}
            />
          </div>

          {/* 5 Concentric Ring Live Legend */}
          <div className="grid grid-cols-5 gap-1 pt-0.5">
            {CRISIS_DOMAIN_ORDER.map((dk) => {
              const meta = CRISIS_DOMAIN_META[dk];
              const dScore = Math.round(safeNum(domainImpacts?.[dk]?.risk_score, 0));
              const ringHex = getRingTargetHex(dk, dScore);
              return (
                <div
                  key={dk}
                  title={`${meta.label}: ${dScore}/100`}
                  className="flex flex-col items-center rounded-md border border-slate-800/80 bg-slate-950/65 px-1 py-1"
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{
                      backgroundColor: ringHex,
                      boxShadow: `0 0 8px ${ringHex}`,
                    }}
                  />
                  <span className="mt-0.5 text-[8px] font-medium text-slate-400">
                    {meta.shortLabel.slice(0, 3)}
                  </span>
                  <span
                    className="font-mono text-[9px] font-bold tabular-nums"
                    style={{ color: ringHex }}
                  >
                    {dScore}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
