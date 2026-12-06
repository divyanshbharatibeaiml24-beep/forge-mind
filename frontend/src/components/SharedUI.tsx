import React, { useEffect, useRef } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Loader2, Terminal, XCircle } from 'lucide-react';
import { LiveEvent, StageStatus } from '../types';

export const GlassCard: React.FC<{
  children: React.ReactNode;
  className?: string;
  glow?: 'cyan' | 'green' | 'red' | 'amber' | 'violet' | 'none';
}> = ({ children, className = '', glow = 'none' }) => {
  const glowStyle =
    glow === 'green'
      ? 'border-[#00FF88]/40 shadow-[0_0_25px_-8px_rgba(0,255,136,0.28)]'
      : glow === 'red'
      ? 'border-[#FF3B6E]/40 shadow-[0_0_25px_-8px_rgba(255,59,110,0.28)]'
      : glow === 'amber'
      ? 'border-[#FFA500]/40 shadow-[0_0_25px_-8px_rgba(255,165,0,0.25)]'
      : glow === 'violet'
      ? 'border-[#A855F7]/40 shadow-[0_0_25px_-8px_rgba(168,85,247,0.28)]'
      : glow === 'cyan'
      ? 'border-[#00D4FF]/40 shadow-[0_0_25px_-8px_rgba(0,212,255,0.28)]'
      : '';

  return <div className={`glass-card rounded-2xl p-5 ${glowStyle} ${className}`}>{children}</div>;
};

export const SectionHeader: React.FC<{
  icon: React.ReactNode;
  eyebrow: string;
  title: string;
  description: string;
  actions?: React.ReactNode;
}> = ({ icon, eyebrow, title, description, actions }) => (
  <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 mb-6">
    <div>
      <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#00D4FF] mb-1">{eyebrow}</div>
      <div className="flex items-center gap-3">
        <div className="p-2.5 rounded-xl bg-[#00D4FF]/10 border border-[#00D4FF]/30 text-[#00D4FF]">{icon}</div>
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-white">{title}</h2>
          <p className="text-sm text-slate-400 mt-0.5">{description}</p>
        </div>
      </div>
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
  </div>
);

export const StatusBadge: React.FC<{ status: StageStatus | string; label?: string }> = ({ status, label }) => {
  const s = status.toLowerCase();
  let cls = 'bg-slate-800/80 text-slate-300 border-slate-600/50';
  let icon: React.ReactNode = <Clock className="w-3.5 h-3.5" />;

  if (['passed', 'verified', 'connected', 'ready', 'killed'].includes(s)) {
    cls = 'bg-[#00FF88]/12 text-[#00FF88] border-[#00FF88]/35';
    icon = <CheckCircle2 className="w-3.5 h-3.5" />;
  } else if (['failed', 'duplicate', 'error', 'survived'].includes(s)) {
    cls = 'bg-[#FF3B6E]/12 text-[#FF3B6E] border-[#FF3B6E]/35';
    icon = <XCircle className="w-3.5 h-3.5" />;
  } else if (['warning', 'uncertain'].includes(s)) {
    cls = 'bg-[#FFA500]/12 text-[#FFA500] border-[#FFA500]/35';
    icon = <AlertTriangle className="w-3.5 h-3.5" />;
  } else if (s === 'running') {
    cls = 'bg-[#00D4FF]/15 text-[#00D4FF] border-[#00D4FF]/40';
    icon = <Loader2 className="w-3.5 h-3.5 animate-spin" />;
  }

  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-mono font-medium border ${cls}`}>
      {icon}
      <span>{(label || status).toUpperCase()}</span>
    </span>
  );
};

export interface ToastItem {
  id: string;
  type: 'success' | 'error' | 'warning' | 'info';
  title: string;
  message?: string;
}

export const ToastStack: React.FC<{ toasts: ToastItem[]; onDismiss: (id: string) => void }> = ({ toasts, onDismiss }) => (
  <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2.5 max-w-sm w-full pointer-events-none">
    {toasts.map((t) => {
      const accent =
        t.type === 'success'
          ? 'border-[#00FF88]/50 text-[#00FF88]'
          : t.type === 'error'
          ? 'border-[#FF3B6E]/50 text-[#FF3B6E]'
          : t.type === 'warning'
          ? 'border-[#FFA500]/50 text-[#FFA500]'
          : 'border-[#00D4FF]/50 text-[#00D4FF]';
      return (
        <div
          key={t.id}
          className={`pointer-events-auto glass-card rounded-xl p-3.5 border ${accent} flex items-start justify-between gap-3`}
        >
          <div>
            <div className="text-sm font-semibold text-white">{t.title}</div>
            {t.message && <div className="text-xs text-slate-300 mt-0.5">{t.message}</div>}
          </div>
          <button onClick={() => onDismiss(t.id)} className="text-slate-400 hover:text-white text-xs">
            ✕
          </button>
        </div>
      );
    })}
  </div>
);

export const ConfirmModal: React.FC<{
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}> = ({ open, title, description, confirmLabel = 'Confirm', danger = false, onConfirm, onCancel }) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
      <div className="glass-card rounded-2xl max-w-md w-full p-6 border border-[#00D4FF]/30">
        <h3 className="text-lg font-bold text-white">{title}</h3>
        <p className="text-sm text-slate-300 mt-2">{description}</p>
        <div className="flex justify-end gap-3 mt-6">
          <button
            onClick={onCancel}
            className="px-4 py-2 rounded-xl text-sm font-medium bg-slate-800/80 text-slate-300 hover:bg-slate-700"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className={`px-4 py-2 rounded-xl text-sm font-semibold ${
              danger
                ? 'bg-[#FF3B6E] text-white hover:bg-[#FF3B6E]/90'
                : 'bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};

export const LiveEventTerminal: React.FC<{ events: LiveEvent[]; maxHeight?: string }> = ({
  events,
  maxHeight = '320px',
}) => {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [events.length]);

  const stageColor = (stage: string) => {
    const s = stage.toUpperCase();
    if (s.includes('REPO')) return 'text-[#00D4FF]';
    if (s.includes('BASELINE')) return 'text-sky-400';
    if (s.includes('REPODNA')) return 'text-[#A855F7]';
    if (s.includes('NEEDFINDER') || s.includes('NOVELTY')) return 'text-amber-400';
    if (s.includes('BEHAVIOR')) return 'text-fuchsia-400';
    if (s.includes('PROOF')) return 'text-indigo-400';
    if (s.includes('TRUST')) return 'text-[#00FF88]';
    return 'text-slate-300';
  };

  return (
    <GlassCard className="p-0 overflow-hidden">
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-[#00D4FF]/15 bg-[#050b1d]/90">
        <div className="flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-[#00D4FF]">
          <Terminal className="w-4 h-4" />
          <span>Live Pipeline Execution Feed</span>
        </div>
        <span className="text-[11px] font-mono text-slate-400">{events.length} events</span>
      </div>
      <div
        className="p-3.5 font-mono text-xs overflow-y-auto space-y-1.5 bg-[#030713]/90"
        style={{ maxHeight }}
      >
        {events.length === 0 ? (
          <div className="text-slate-500 italic">Awaiting pipeline activity... Load a repository to begin.</div>
        ) : (
          events.map((ev) => {
            const ts = ev.timestamp.split('T')[1]?.slice(0, 8) || ev.timestamp;
            const dot =
              ev.level === 'success'
                ? 'text-[#00FF88]'
                : ev.level === 'error'
                ? 'text-[#FF3B6E]'
                : ev.level === 'warning'
                ? 'text-[#FFA500]'
                : 'text-[#00D4FF]';
            return (
              <div key={ev.id} className="flex items-start gap-2 leading-relaxed">
                <span className="text-slate-500 shrink-0">[{ts}]</span>
                <span className={`${dot} shrink-0`}>●</span>
                <span className={`font-semibold shrink-0 ${stageColor(ev.stage)}`}>[{ev.stage}]</span>
                {ev.task_id && (
                  <span className="px-1.5 py-0.2 rounded bg-[#A855F7]/15 text-[#A855F7] border border-[#A855F7]/30 shrink-0">
                    {ev.task_id}
                  </span>
                )}
                <span className="text-slate-200 break-words flex-1">{ev.message}</span>
                {ev.duration_ms != null && (
                  <span className="text-slate-500 shrink-0">{ev.duration_ms.toFixed(0)}ms</span>
                )}
              </div>
            );
          })
        )}
        <div ref={bottomRef} />
      </div>
    </GlassCard>
  );
};
