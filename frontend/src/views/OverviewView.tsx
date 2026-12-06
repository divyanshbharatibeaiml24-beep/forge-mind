import React from 'react';
import {
  Activity,
  Cpu,
  FlaskConical,
  GitBranch,
  Play,
  Rocket,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { KPIs, NavKey, PipelineState, StageStatus } from '../types';
import { PlotlyChart } from '../components/PlotlyChart';
import { GlassCard, LiveEventTerminal, SectionHeader, StatusBadge } from '../components/SharedUI';

const STAGES = [
  { key: 'repository', label: 'Repo Manager' },
  { key: 'baseline', label: 'Baseline Gate' },
  { key: 'repodna', label: 'RepoDNA' },
  { key: 'needfinder', label: 'NeedFinder' },
  { key: 'novelty', label: 'Novelty Gate' },
  { key: 'behaviorspace', label: 'BehaviorSpace' },
  { key: 'proofengine', label: 'ProofEngine' },
  { key: 'trustgate', label: 'TrustGate' },
];

function statusColor(s: StageStatus | undefined): string {
  if (s === 'passed') return '#00FF88';
  if (s === 'failed') return '#FF3B6E';
  if (s === 'warning') return '#FFA500';
  if (s === 'running') return '#00D4FF';
  return '#475569';
}

export const OverviewView: React.FC<{
  state: PipelineState;
  kpis: KPIs;
  busy: boolean;
  useLlm: boolean;
  setUseLlm: (v: boolean) => void;
  onRunAll: () => void;
  onLoadSample: () => void;
  onNavigate: (k: NavKey) => void;
}> = ({ state, kpis, busy, useLlm, setUseLlm, onRunAll, onLoadSample, onNavigate }) => {
  // 1. Pipeline Progress Node-Link Diagram (Plotly)
  const pipelinePlotData = [
    {
      x: STAGES.map((_, idx) => idx),
      y: STAGES.map(() => 1),
      mode: 'lines',
      line: { color: 'rgba(0, 212, 255, 0.35)', width: 3 },
      hoverinfo: 'skip',
      showlegend: false,
    },
    {
      x: STAGES.map((_, idx) => idx),
      y: STAGES.map(() => 1),
      mode: 'markers+text',
      text: STAGES.map((s) => s.label),
      textposition: 'top center',
      textfont: { color: '#e2e8f0', size: 11, family: 'Inter, sans-serif' },
      customdata: STAGES.map((s) => (state.stage_statuses[s.key] || 'idle').toUpperCase()),
      hovertemplate: '<b>%{text}</b><br>Status: %{customdata}<extra></extra>',
      marker: {
        size: 22,
        color: STAGES.map((s) => statusColor(state.stage_statuses[s.key])),
        line: { color: '#040814', width: 2 },
      },
      showlegend: false,
    },
  ];

  // 2. Gantt-Style Execution Timeline (Plotly)
  const timings = state.stage_timings || [];
  const ganttData =
    timings.length > 0
      ? [
          {
            type: 'bar',
            orientation: 'h',
            y: timings.map((t, i) => `${t.stage.toUpperCase()} #${i + 1}`),
            x: timings.map((t) => Math.max(t.duration_ms / 1000.0, 0.05)),
            text: timings.map((t) => `${(t.duration_ms / 1000.0).toFixed(2)}s (${t.status})`),
            textposition: 'auto',
            marker: {
              color: timings.map((t) => statusColor(t.status)),
            },
            hovertemplate: '<b>%{y}</b><br>Duration: %{x:.2f}s<extra></extra>',
          },
        ]
      : [];

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<Activity className="w-6 h-6" />}
        eyebrow="Autonomous Task Factory Command Center"
        title="Pipeline Overview & Live Telemetry"
        description="Orchestrate repository analysis, feature discovery, behavioral diversification, reference proofing, and Harbor NOP/ORACLE validation."
        actions={
          <>
            <label className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900/80 border border-slate-700/70 text-xs font-medium text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={useLlm}
                onChange={(e) => setUseLlm(e.target.checked)}
                className="accent-[#A855F7] rounded"
              />
              <span>Use NVIDIA LLM (when configured)</span>
            </label>
            {!state.repository && (
              <button
                onClick={onLoadSample}
                disabled={busy}
                className="px-4 py-2 rounded-xl text-sm font-semibold border border-[#A855F7]/50 bg-[#A855F7]/15 text-[#d8b4fe] hover:bg-[#A855F7]/25 disabled:opacity-50 flex items-center gap-2"
              >
                <GitBranch className="w-4 h-4" />
                Load Sample Python Repo
              </button>
            )}
            <button
              onClick={onRunAll}
              disabled={busy || !state.repository}
              className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90 disabled:opacity-40 flex items-center gap-2 shadow-[0_0_20px_-4px_rgba(0,212,255,0.6)]"
            >
              <Play className="w-4 h-4 fill-current" />
              Run Full End-to-End Pipeline
            </button>
          </>
        }
      />

      {/* Pipeline Progress Flowchart */}
      <GlassCard>
        <div className="flex items-center justify-between mb-2">
          <div>
            <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold">
              End-to-End Factory Stages
            </div>
            <p className="text-xs text-slate-400">
              Real-time state across Repository Manager, Baseline Gate, RepoDNA, NeedFinder, Novelty, BehaviorSpace, ProofEngine, and TrustGate
            </p>
          </div>
          <StatusBadge status={kpis.release_ready ? 'passed' : 'idle'} label={kpis.release_ready ? 'RELEASE READY' : `${kpis.completed_stages}/${kpis.total_stages} GATES`} />
        </div>
        <PlotlyChart
          height={170}
          data={pipelinePlotData}
          layout={{
            margin: { l: 40, r: 40, t: 24, b: 16 },
            xaxis: { visible: false, range: [-0.6, 7.6] },
            yaxis: { visible: false, range: [0.5, 1.55] },
          }}
        />
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2 mt-2">
          {STAGES.map((st) => {
            const val = state.stage_statuses[st.key] || 'idle';
            const navTarget: NavKey =
              st.key === 'baseline' ? 'repo' : (st.key as NavKey);
            return (
              <button
                key={st.key}
                onClick={() => onNavigate(navTarget)}
                className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 hover:border-[#00D4FF]/40 text-left transition"
              >
                <div className="text-[11px] font-semibold text-slate-200 truncate">{st.label}</div>
                <div className="mt-1.5">
                  <StatusBadge status={val} />
                </div>
              </button>
            );
          })}
        </div>
      </GlassCard>

      {/* Module Quick Launch Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        <GlassCard glow={state.repodna ? 'violet' : 'none'}>
          <div className="flex items-center justify-between">
            <span className="text-[11px] uppercase tracking-[0.16em] text-[#A855F7] font-semibold">Module 01</span>
            <Cpu className="w-4 h-4 text-[#A855F7]" />
          </div>
          <h3 className="text-lg font-bold text-white mt-2">RepoDNA</h3>
          <p className="text-xs text-slate-400 mt-1">
            {state.repodna
              ? `${state.repodna.modules.length} modules · ${state.repodna.extension_points.length} extension points · ${state.repodna.dependencies.length} edges`
              : 'Extract AST symbols, dependency graph, and grounded extension points.'}
          </p>
          <button
            onClick={() => onNavigate('repodna')}
            className="mt-4 text-xs font-semibold text-[#00D4FF] hover:underline"
          >
            Open RepoDNA Workspace →
          </button>
        </GlassCard>

        <GlassCard glow={state.candidates.length ? 'cyan' : 'none'}>
          <div className="flex items-center justify-between">
            <span className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold">Module 02–03</span>
            <Sparkles className="w-4 h-4 text-[#00D4FF]" />
          </div>
          <h3 className="text-lg font-bold text-white mt-2">NeedFinder & BehaviorSpace</h3>
          <p className="text-xs text-slate-400 mt-1">
            {state.behaviorspace
              ? `5 tasks selected · Mean behavioral diversity ${(state.behaviorspace.mean_diversity * 100).toFixed(0)}%`
              : `${state.candidates.length} candidates discovered. Select 5 distinct behavioral dimensions.`}
          </p>
          <button
            onClick={() => onNavigate('behaviorspace')}
            className="mt-4 text-xs font-semibold text-[#00D4FF] hover:underline"
          >
            Inspect 5-Task Matrix →
          </button>
        </GlassCard>

        <GlassCard glow={kpis.proof_passed === 5 ? 'green' : 'none'}>
          <div className="flex items-center justify-between">
            <span className="text-[11px] uppercase tracking-[0.16em] text-[#00FF88] font-semibold">Module 04</span>
            <FlaskConical className="w-4 h-4 text-[#00FF88]" />
          </div>
          <h3 className="text-lg font-bold text-white mt-2">ProofEngine</h3>
          <p className="text-xs text-slate-400 mt-1">
            {kpis.proof_passed > 0
              ? `${kpis.proof_passed}/5 isolated patches proven · Avg mutation score ${kpis.avg_mutation_score ?? 'N/A'}%`
              : 'Generate isolated reference patches, feature/regression tests, and AST mutations.'}
          </p>
          <button
            onClick={() => onNavigate('proofengine')}
            className="mt-4 text-xs font-semibold text-[#00D4FF] hover:underline"
          >
            Open ProofEngine →
          </button>
        </GlassCard>

        <GlassCard glow={kpis.release_ready ? 'green' : 'none'}>
          <div className="flex items-center justify-between">
            <span className="text-[11px] uppercase tracking-[0.16em] text-[#00FF88] font-semibold">Module 05</span>
            <ShieldCheck className="w-4 h-4 text-[#00FF88]" />
          </div>
          <h3 className="text-lg font-bold text-white mt-2">TrustGate & Harbor</h3>
          <p className="text-xs text-slate-400 mt-1">
            NOP {kpis.nop_passed}/5 (0.0) · ORACLE {kpis.oracle_passed}/5 (1.0) · Release Gate{' '}
            {kpis.release_ready ? 'OPEN' : 'LOCKED'}
          </p>
          <button
            onClick={() => onNavigate('trustgate')}
            className="mt-4 text-xs font-semibold text-[#00D4FF] hover:underline"
          >
            Open TrustGate Center →
          </button>
        </GlassCard>
      </div>

      {/* Gantt Timeline & Live Terminal */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <GlassCard>
          <div className="flex items-center justify-between mb-3">
            <div>
              <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold">
                Execution Duration Telemetry
              </div>
              <h3 className="text-base font-bold text-white">Gantt-Style Stage Execution Timeline</h3>
            </div>
            <Rocket className="w-4 h-4 text-[#A855F7]" />
          </div>
          {ganttData.length > 0 ? (
            <PlotlyChart
              height={300}
              data={ganttData}
              layout={{
                margin: { l: 130, r: 24, t: 16, b: 40 },
                xaxis: { title: 'Duration (seconds)' },
                yaxis: { autorange: 'reversed' },
              }}
            />
          ) : (
            <div className="h-[300px] flex items-center justify-center text-sm text-slate-500 border border-dashed border-slate-800 rounded-xl">
              No pipeline stages executed yet. Run a stage to record real execution durations.
            </div>
          )}
        </GlassCard>

        <LiveEventTerminal events={state.events} maxHeight="300px" />
      </div>
    </div>
  );
};
