import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bot,
  Download,
  Send,
  Sparkles,
  Terminal,
  X,
} from 'lucide-react';
import { fetchCopilotSuggestions, sendCopilotCommand } from '../../lib/api';
import { useCommandStore } from '../../store/useCommandStore';
import { cn } from '../../lib/utils';
import type { CopilotBriefingCard } from '../../types';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  actions?: string[];
  cards?: CopilotBriefingCard[];
  markdownReport?: string | null;
}

const TONE_CLASSES: Record<string, string> = {
  cyan: 'border-cyan-400/40 bg-cyan-500/12 text-cyan-200',
  emerald: 'border-emerald-400/40 bg-emerald-500/12 text-emerald-200',
  amber: 'border-amber-400/40 bg-amber-500/12 text-amber-200',
  rose: 'border-rose-400/45 bg-rose-500/15 text-rose-200',
  purple: 'border-purple-400/40 bg-purple-500/12 text-purple-200',
};

export function CopilotDrawer() {
  const queryClient = useQueryClient();
  const activeCitySlug = useCommandStore((s) => s.activeCitySlug);
  const cities = useCommandStore((s) => s.cities);
  const activeCity = cities.find((c) => c.slug === activeCitySlug) ?? cities[0];
  const copilotOpen = useCommandStore((s) => s.copilotOpen);
  const setCopilotOpen = useCommandStore((s) => s.setCopilotOpen);
  const setActiveModule = useCommandStore((s) => s.setActiveModule);
  const flyToTarget = useCommandStore((s) => s.flyToTarget);

  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const { data: suggestionsData } = useQuery({
    queryKey: ['copilot-suggestions', activeCitySlug],
    queryFn: fetchCopilotSuggestions,
    enabled: copilotOpen,
    staleTime: 60_000,
    retry: 1,
  });

  // Seed a clean city-specific welcome message when city switches
  useEffect(() => {
    setMessages([
      {
        id: `welcome-${activeCitySlug}`,
        role: 'assistant',
        text: `${activeCity?.name ?? 'Şehir'} AI Komuta Copilot'u hazır. Doğal Türkçe komutlarla vana kapatabilir, yol çalışması veya trafo arızası başlatabilir, acil servis yoğunluğu ekleyebilir ya da anlık yönetici brifingi üretebilirsiniz.`,
      },
    ]);
  }, [activeCitySlug, activeCity?.name]);

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: 'smooth',
    });
  }, [messages]);

  const commandMutation = useMutation({
    mutationFn: sendCopilotCommand,
    onSuccess: (res) => {
      setMessages((prev) => [
        ...prev,
        {
          id: `bot-${Date.now()}`,
          role: 'assistant',
          text: res.reply,
          actions: res.actions_executed,
          cards: res.briefing_cards,
          markdownReport: res.markdown_report,
        },
      ]);

      if (res.focus_module) {
        setActiveModule(res.focus_module);
      }
      if (
        res.focus_camera &&
        Number.isFinite(res.focus_camera.lng) &&
        Number.isFinite(res.focus_camera.lat)
      ) {
        flyToTarget(res.focus_camera);
      }

      // Refresh active city's simulation caches immediately
      queryClient.invalidateQueries({ queryKey: ['water-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['traffic-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['energy-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['health-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['education-network', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['cascade-status', activeCitySlug] });
      queryClient.invalidateQueries({ queryKey: ['overview-kpis', activeCitySlug] });
    },
    onError: (err: Error) => {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: 'assistant',
          text: `Komut işlenirken hata oluştu: ${err.message}`,
        },
      ]);
    },
  });

  if (!copilotOpen) return null;

  const executePrompt = (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || commandMutation.isPending) return;
    setMessages((prev) => [
      ...prev,
      { id: `usr-${Date.now()}`, role: 'user', text: trimmed },
    ]);
    setInput('');
    commandMutation.mutate(trimmed);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    executePrompt(input);
  };

  const handleDownloadMarkdown = (md: string) => {
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${activeCitySlug}-komuta-brifingi.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const suggestions = suggestionsData?.suggestions ?? [];

  return (
    <aside
      aria-label="AI Şehir Komuta Copilot"
      className="hud-glass fixed left-3 bottom-20 z-30 flex h-[480px] w-[390px] max-w-[calc(100vw-24px)] flex-col overflow-hidden rounded-2xl border border-cyan-400/40 shadow-2xl md:left-[168px]"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyan-500/20 px-3.5 py-2.5">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-cyan-400/45 bg-cyan-500/20 text-cyan-200">
            <Bot className="h-4 w-4" />
          </div>
          <div>
            <div className="flex items-center gap-1.5">
              <h2 className="text-xs font-bold tracking-wide text-slate-50">
                AI Komuta Copilot
              </h2>
              <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-cyan-200">
                {activeCity?.name ?? activeCitySlug}
              </span>
            </div>
            <p className="text-[10px] text-slate-400">
              Doğal Dil Simülasyon & Brifing Motoru
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setCopilotOpen(false)}
          aria-label="Copilot Kapat"
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white cursor-pointer"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Quick City-Aware Command Chips */}
      {suggestions.length > 0 && (
        <div className="border-b border-slate-800/80 bg-slate-950/50 px-3 py-2">
          <div className="mb-1 flex items-center gap-1 text-[9.5px] font-semibold uppercase tracking-wider text-slate-400">
            <Sparkles className="h-3 w-3 text-cyan-400" />
            Hızlı Operasyon Komutları
          </div>
          <div className="flex flex-wrap gap-1">
            {suggestions.slice(0, 4).map((s) => (
              <button
                key={s}
                type="button"
                disabled={commandMutation.isPending}
                onClick={() => executePrompt(s)}
                className="max-w-full truncate rounded-lg border border-cyan-500/25 bg-slate-900/80 px-2 py-1 text-[10px] text-cyan-200 transition hover:border-cyan-400/55 hover:bg-cyan-500/18 disabled:opacity-50 cursor-pointer"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Messages */}
      <div
        ref={scrollRef}
        className="hud-scroll flex-1 space-y-2.5 overflow-y-auto px-3 py-3"
      >
        {messages.map((m) => (
          <div
            key={m.id}
            className={cn(
              'flex flex-col gap-1.5',
              m.role === 'user' ? 'items-end' : 'items-start',
            )}
          >
            <div
              className={cn(
                'max-w-[92%] rounded-xl px-3 py-2 text-[11.5px] leading-relaxed',
                m.role === 'user'
                  ? 'border border-cyan-400/40 bg-cyan-500/20 text-cyan-50'
                  : 'border border-slate-800 bg-slate-950/80 text-slate-200',
              )}
            >
              <p>{m.text}</p>

              {m.actions && m.actions.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {m.actions.map((act) => (
                    <span
                      key={act}
                      className="inline-flex items-center gap-1 rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[9.5px] text-emerald-300 border border-emerald-500/30"
                    >
                      <Terminal className="h-2.5 w-2.5" />
                      {act}
                    </span>
                  ))}
                </div>
              )}

              {m.cards && m.cards.length > 0 && (
                <div className="mt-2 grid grid-cols-2 gap-1.5">
                  {m.cards.map((card, idx) => (
                    <div
                      key={`${card.title}-${idx}`}
                      className={cn(
                        'rounded-lg border px-2 py-1.5',
                        TONE_CLASSES[card.tone] ?? TONE_CLASSES.cyan,
                      )}
                    >
                      <div className="text-[9px] opacity-80">{card.title}</div>
                      <div className="font-mono text-xs font-bold">{card.value}</div>
                      <div className="truncate text-[9px] opacity-85">{card.detail}</div>
                    </div>
                  ))}
                </div>
              )}

              {m.markdownReport && (
                <button
                  type="button"
                  onClick={() => handleDownloadMarkdown(m.markdownReport!)}
                  className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/45 bg-cyan-500/18 px-2.5 py-1 text-[10.5px] font-semibold text-cyan-100 hover:bg-cyan-500/30 cursor-pointer"
                >
                  <Download className="h-3 w-3" />
                  <span>Yönetici Brifingini İndir (.md)</span>
                </button>
              )}
            </div>
          </div>
        ))}
        {commandMutation.isPending && (
          <div className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/25 bg-slate-950/70 px-3 py-1.5 text-[11px] text-cyan-300">
            <span className="h-2 w-2 animate-pulse rounded-full bg-cyan-400" />
            Simülasyon motoru çalıştırılıyor...
          </div>
        )}
      </div>

      {/* Command Input */}
      <form
        onSubmit={handleSubmit}
        className="flex items-center gap-1.5 border-t border-cyan-500/20 bg-slate-950/75 p-2.5"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={`Örn. "${suggestions[0] ?? 'Durum brifingi üret'}"`}
          className="flex-1 rounded-xl border border-cyan-500/25 bg-slate-900/90 px-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-400/60 focus:outline-none"
        />
        <button
          type="submit"
          disabled={commandMutation.isPending || !input.trim()}
          aria-label="Komut Gönder"
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-cyan-400/50 bg-cyan-500/25 text-cyan-100 transition hover:bg-cyan-500/40 disabled:opacity-40 cursor-pointer"
        >
          <Send className="h-3.5 w-3.5" />
        </button>
      </form>
    </aside>
  );
}
