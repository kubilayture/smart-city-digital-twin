import {
  Bus,
  Crosshair,
  GraduationCap,
  Loader2,
  PlusCircle,
  Sparkles,
  Users,
  X,
} from 'lucide-react';
import { cn, formatCompact, formatNumber } from '../../lib/utils';
import { useCommandStore } from '../../store/useCommandStore';
import { useEducationStore } from './useEducationStore';
import { useEducationSimMutations } from './useEducationData';
import { buildMergedEducationFacilities } from './educationLayers';
import {
  EDUCATION_STATUS_META,
  getEducationDistrictLabelTr,
  getEducationTypeLabelTr,
  getFacilityColorMeta,
  isFiniteCoord,
  safeFixed,
  safeNum,
} from './utils';
import type { EducationNetworkResponse } from './types';

interface EducationControlPopoverProps {
  network?: EducationNetworkResponse;
}

export function EducationControlPopover({ network }: EducationControlPopoverProps) {
  const activeModule = useCommandStore((s) => s.activeModule);
  const scenariosDrawerOpen = useCommandStore((s) => s.scenariosDrawerOpen);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const selectedFacilityId = useEducationStore((s) => s.selectedFacilityId);
  const clearSelection = useEducationStore((s) => s.clearSelection);
  const isMutating = useEducationStore((s) => s.isMutating);

  const { placeMutation } = useEducationSimMutations();

  const { facilities, placedById } = buildMergedEducationFacilities(network);

  const selectedFacility =
    selectedFacilityId && network
      ? facilities.find((f) => f.id === selectedFacilityId) ?? null
      : null;

  if (activeModule !== 'education' || scenariosDrawerOpen || !selectedFacility) {
    return null;
  }

  const placedInfo = placedById.get(selectedFacility.id);
  const isPlanned = Boolean(selectedFacility.is_planned || placedInfo);
  const statusMeta =
    EDUCATION_STATUS_META[selectedFacility.status] ?? EDUCATION_STATUS_META.optimal;
  const colorMeta = getFacilityColorMeta(selectedFacility);

  const enrolled = safeNum(selectedFacility.enrolled_students, 0);
  const capacity = safeNum(selectedFacility.student_capacity, 0);
  const perClass = safeNum(selectedFacility.students_per_classroom, 0);
  const occupancyPct = safeNum(selectedFacility.occupancy_pct, 0);
  const shuttleBuses = safeNum(selectedFacility.shuttle_buses, 0);
  const relievedStudents = safeNum(selectedFacility.relieved_students, 0);
  const classrooms = safeNum(selectedFacility.classrooms, 0);

  const handleFlyToFacility = () => {
    if (!isFiniteCoord(selectedFacility.lng, selectedFacility.lat)) return;
    flyToTarget({
      lng: selectedFacility.lng,
      lat: selectedFacility.lat,
      zoom: 15.2,
      pitch: 56,
      bearing: 16,
      duration: 1000,
      presetId: 'custom',
    });
  };

  const handlePlaceReliefNearby = () => {
    if (!isFiniteCoord(selectedFacility.lng, selectedFacility.lat)) return;
    const placeType =
      selectedFacility.facility_type === 'high_school' ? 'high_school' : 'primary_school';
    placeMutation.mutate({
      lng: Number((selectedFacility.lng + 0.0022).toFixed(5)),
      lat: Number((selectedFacility.lat + 0.0016).toFixed(5)),
      facility_type: placeType,
      name: `${selectedFacility.neighborhood || getEducationDistrictLabelTr(selectedFacility.district_slug)} Yeni ${placeType === 'high_school' ? 'Lisesi' : 'İlkokulu'}`,
      district: 'all',
    });
  };

  return (
    <div className="pointer-events-none fixed bottom-[76px] left-1/2 z-30 w-[460px] max-w-[calc(100vw-24px)] -translate-x-1/2">
      <div
        className={cn(
          'hud-glass pointer-events-auto relative overflow-hidden rounded-2xl border p-3.5 shadow-[0_16px_48px_rgba(0,0,0,0.72)]',
          isPlanned ? 'border-emerald-400/50' : 'border-indigo-400/35',
        )}
      >
        {/* Loading top progress bar */}
        {isMutating && (
          <div className="absolute inset-x-0 top-0 h-0.5 overflow-hidden bg-indigo-950">
            <div className="h-full w-1/2 animate-pulse bg-gradient-to-r from-transparent via-indigo-400 to-transparent" />
          </div>
        )}

        {/* Header */}
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{
                  backgroundColor: colorMeta.hex,
                  boxShadow: `0 0 10px ${colorMeta.hex}`,
                }}
              />
              <h3 className="truncate text-sm font-semibold text-slate-50">
                {selectedFacility.name}
              </h3>
              {isPlanned ? (
                <span className="shrink-0 rounded border border-emerald-400/60 bg-emerald-500/24 px-1.5 py-0.5 text-[10px] font-bold text-emerald-100">
                  YENİ TESİS
                </span>
              ) : (
                <span
                  className={cn(
                    'shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold',
                    statusMeta.badgeClass,
                  )}
                >
                  {statusMeta.label}
                </span>
              )}
            </div>

            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
              <span className="rounded border border-indigo-400/35 bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-200">
                {getEducationTypeLabelTr(selectedFacility.facility_type)}
              </span>
              <span className="text-slate-600">•</span>
              <span>{getEducationDistrictLabelTr(selectedFacility.district_slug)}</span>
              {selectedFacility.neighborhood && (
                <>
                  <span className="text-slate-600">/</span>
                  <span className="text-slate-300">{selectedFacility.neighborhood}</span>
                </>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {isMutating && <Loader2 className="h-4 w-4 animate-spin text-indigo-300" />}
            <button
              type="button"
              onClick={handleFlyToFacility}
              title="Kamerayı Kuruma Odakla"
              className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-indigo-300 cursor-pointer"
            >
              <Crosshair className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={clearSelection}
              title="Kapat"
              className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800/80 hover:text-white cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* 4 Telemetry Metrics */}
        <div className="mt-2.5 grid grid-cols-4 gap-1.5">
          <div className="hud-card rounded-lg px-2 py-1.5">
            <div className="flex items-center gap-0.5 text-[9px] uppercase text-slate-400">
              <Users className="h-2.5 w-2.5 text-indigo-300" />
              <span>Öğrenci / Kap.</span>
            </div>
            <div className="font-mono text-xs font-bold text-slate-100 tabular-nums">
              {formatCompact(enrolled)}
              <span className="text-[9px] font-normal text-slate-400">
                /{formatCompact(capacity)}
              </span>
            </div>
          </div>

          <div className="hud-card rounded-lg px-2 py-1.5">
            <div className="flex items-center gap-0.5 text-[9px] uppercase text-slate-400">
              <GraduationCap className="h-2.5 w-2.5 text-indigo-300" />
              <span>Derslik Başına</span>
            </div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: colorMeta.hex }}
            >
              {safeFixed(perClass, 1)}
              <span className="text-[9px] font-normal text-slate-400"> öğr</span>
            </div>
          </div>

          <div className="hud-card rounded-lg px-2 py-1.5">
            <div className="text-[9px] uppercase text-slate-400">Doluluk (%)</div>
            <div
              className="font-mono text-xs font-bold tabular-nums"
              style={{ color: colorMeta.hex }}
            >
              %{safeFixed(occupancyPct, 0)}
            </div>
          </div>

          <div className="hud-card rounded-lg px-2 py-1.5">
            <div className="flex items-center gap-0.5 text-[9px] uppercase text-slate-400">
              <Bus className="h-2.5 w-2.5 text-amber-300" />
              <span>Servis Aracı</span>
            </div>
            <div className="font-mono text-xs font-bold text-amber-200 tabular-nums">
              {formatNumber(shuttleBuses)}
            </div>
          </div>
        </div>

        {/* Occupancy Progress Bar */}
        <div className="mt-2 space-y-1">
          <div className="flex items-center justify-between text-[10px]">
            <span className="text-slate-400">
              {classrooms > 0 ? `${formatNumber(classrooms)} Derslik • ` : ''}
              Kapasite: {formatNumber(capacity)}
            </span>
            <span className="font-mono font-semibold text-slate-200 tabular-nums">
              %{safeFixed(occupancyPct, 1)}
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-900/90">
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{
                width: `${Math.max(3, Math.min(100, occupancyPct))}%`,
                backgroundColor: colorMeta.hex,
                boxShadow: `0 0 10px ${colorMeta.hex}`,
              }}
            />
          </div>
        </div>

        {/* Relieved Students Badge (if eased by a placed school) */}
        {!isPlanned && relievedStudents > 0 && (
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-xl border border-emerald-400/45 bg-emerald-500/14 px-2.5 py-1.5 text-[11px]">
            <div className="flex items-center gap-1.5 text-emerald-200">
              <Sparkles className="h-3.5 w-3.5 shrink-0 text-emerald-300" />
              <span className="font-semibold">
                Yeni tesis ile yoğunluk rahatlatıldı
              </span>
            </div>
            <span className="shrink-0 rounded border border-emerald-400/50 bg-emerald-500/20 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-100 tabular-nums">
              -{formatNumber(relievedStudents)} öğrenci
            </span>
          </div>
        )}

        {/* Placed Facility Impact Footer */}
        {placedInfo && (
          <div className="mt-2.5 grid grid-cols-3 gap-1.5 rounded-xl border border-emerald-400/40 bg-emerald-950/45 px-2.5 py-2 text-[10px]">
            <div>
              <div className="text-emerald-300/80">Kapsanan Nüfus</div>
              <div className="font-mono font-bold text-emerald-100 tabular-nums">
                {formatCompact(safeNum(placedInfo.covered_population, 0))}
              </div>
            </div>
            <div>
              <div className="text-emerald-300/80">Rahatlayan Okul</div>
              <div className="font-mono font-bold text-emerald-100 tabular-nums">
                {formatNumber(safeNum(placedInfo.relieved_schools_count, 0))} okul
              </div>
            </div>
            <div>
              <div className="text-emerald-300/80">Sınıf Düşüşü</div>
              <div className="font-mono font-bold text-emerald-200 tabular-nums">
                -{safeFixed(placedInfo.avg_class_size_drop, 1)} öğr/snf
              </div>
            </div>
          </div>
        )}

        {/* Quick Nearby Relief School Button for Overloaded / Crowded Schools */}
        {!isPlanned &&
          (selectedFacility.status === 'overloaded' ||
            selectedFacility.status === 'crowded') && (
            <button
              type="button"
              disabled={isMutating}
              onClick={handlePlaceReliefNearby}
              className="mt-2.5 flex w-full items-center justify-center gap-1.5 rounded-xl border border-emerald-400/55 bg-emerald-500/18 px-3 py-1.5 text-xs font-semibold text-emerald-100 transition hover:bg-emerald-500/30 disabled:opacity-50 cursor-pointer"
            >
              <PlusCircle className="h-3.5 w-3.5 text-emerald-300" />
              <span>Yakına Rahatlatıcı Yeni Okul Yerleştir</span>
            </button>
          )}
      </div>
    </div>
  );
}
