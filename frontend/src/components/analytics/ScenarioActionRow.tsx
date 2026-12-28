import { BookmarkPlus, Check, RotateCcw } from 'lucide-react';
import { cn } from '../../lib/utils';

type SaveTone = 'amber' | 'purple' | 'emerald' | 'indigo' | 'cyan';

const SAVE_TONE_CLASSES: Record<SaveTone, string> = {
  amber: 'border-amber-400/45 bg-amber-500/18 text-amber-100 hover:bg-amber-500/30',
  purple: 'border-purple-400/45 bg-purple-500/18 text-purple-100 hover:bg-purple-500/30',
  emerald: 'border-emerald-400/45 bg-emerald-500/18 text-emerald-100 hover:bg-emerald-500/30',
  indigo: 'border-indigo-400/50 bg-indigo-500/20 text-indigo-100 hover:bg-indigo-500/32',
  cyan: 'border-cyan-400/45 bg-cyan-500/18 text-cyan-100 hover:bg-cyan-500/30',
};

interface ScenarioActionRowProps {
  resetLabel?: string;
  saveLabel?: string;
  resetDisabled?: boolean;
  saveDisabled?: boolean;
  savedToast: boolean;
  saveTone?: SaveTone;
  resetToneClass?: string;
  onReset: () => void;
  onSave: () => void;
}

export function ScenarioActionRow({
  resetLabel = 'Tümünü Sıfırla',
  saveLabel = 'Senaryo Kaydet',
  resetDisabled = false,
  saveDisabled = false,
  savedToast,
  saveTone = 'amber',
  resetToneClass = 'border-cyan-400/40 bg-cyan-500/18 text-cyan-100 hover:bg-cyan-500/30',
  onReset,
  onSave,
}: ScenarioActionRowProps) {
  return (
    <div className="grid grid-cols-2 gap-2 pt-1">
      <button
        type="button"
        disabled={resetDisabled}
        onClick={onReset}
        className={cn(
          'flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition disabled:opacity-45 cursor-pointer',
          resetToneClass,
        )}
      >
        <RotateCcw className="h-3.5 w-3.5 shrink-0" />
        <span className="truncate">{resetLabel}</span>
      </button>

      <button
        type="button"
        disabled={saveDisabled}
        onClick={onSave}
        className={cn(
          'flex items-center justify-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition disabled:opacity-50 cursor-pointer',
          SAVE_TONE_CLASSES[saveTone],
        )}
      >
        {savedToast ? (
          <>
            <Check className="h-3.5 w-3.5 text-emerald-300" />
            <span className="text-emerald-200">Kaydedildi</span>
          </>
        ) : (
          <>
            <BookmarkPlus className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">{saveLabel}</span>
          </>
        )}
      </button>
    </div>
  );
}
