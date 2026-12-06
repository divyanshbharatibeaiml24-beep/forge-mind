import React, { useMemo } from 'react';
import { CheckCircle2, Lock, Play, ShieldCheck, Unlock, XCircle } from 'lucide-react';
import { PipelineState, TaskSpec } from '../types';
import { PlotlyChart } from '../components/PlotlyChart';
import { GlassCard, SectionHeader, StatusBadge } from '../components/SharedUI';

export const TrustGateView: React.FC<{
  state: PipelineState;
  busy: boolean;
  onRunAll: () => void;
  onRunOne: (taskId: string) => void;
}> = ({ state, busy, onRunAll, onRunOne }) => {
  const tasks: TaskSpec[] = state.tasks || [];
  const rg = state.release_gate;

  const summaryChartData = useMemo(() => {
    const validated = tasks.filter((t) => t.trustgate);
    if (!validated.length) return [];
    return [
      {
        x: validated.map((t) => t.task_id),
        y: validated.map((t) => t.trustgate?.nop.actual_reward ?? -0.1),
        name: 'NOP Reward (Target 0.0)',
        type: 'bar',
        marker: {
          color: validated.map((t) => (t.trustgate?.nop.reward_matched ? '#00D4FF' : '#FF3B6E')),
        },
      },
      {
        x: validated.map((t) => t.task_id),
        y: validated.map((t) => t.trustgate?.oracle.actual_reward ?? -0.1),
        name: 'ORACLE Reward (Target 1.0)',
        type: 'bar',
        marker: {
          color: validated.map((t) => (t.trustgate?.oracle.reward_matched ? '#00FF88' : '#FF3B6E')),
        },
      },
    ];
  }, [tasks]);

  const allProofReady = tasks.length === 5 && tasks.every((t) => t.proof);

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<ShieldCheck className="w-6 h-6" />}
        eyebrow="Module 05 · Harbor 0.25.x Validation Command Center"
        title="TrustGate Validation & Release Gate"
        description="Independently package all five tasks and run separate NOP (expected reward 0.0) and ORACLE (expected reward 1.0) validation."
        actions={
          <button
            onClick={onRunAll}
            disabled={busy || !allProofReady}
            className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00FF88] text-slate-950 hover:bg-[#00FF88]/90 disabled:opacity-40 flex items-center gap-2 shadow-[0_0_24px_-4px_rgba(0,255,136,0.5)]"
          >
            <Play className="w-4 h-4 fill-current" />
            Run Harbor NOP & ORACLE Validation (All 5)
          </button>
        }
      />

      {/* Final Release Gate Banner */}
      <GlassCard glow={rg.ready_for_release ? 'green' : 'amber'}>
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div
              className={`p-3 rounded-2xl border ${
                rg.ready_for_release
                  ? 'bg-[#00FF88]/15 border-[#00FF88]/50 text-[#00FF88]'
                  : 'bg-[#FFA500]/15 border-[#FFA500]/50 text-[#FFA500]'
              }`}
            >
              {rg.ready_for_release ? <Unlock className="w-7 h-7" /> : <Lock className="w-7 h-7" />}
            </div>
            <div>
              <div className="text-[11px] uppercase tracking-[0.16em] font-semibold text-slate-400">
                Final Track 1 Release Gate
              </div>
              <h3 className={`text-xl font-extrabold ${rg.ready_for_release ? 'text-[#00FF88]' : 'text-white'}`}>
                {rg.ready_for_release
                  ? 'ALL MANDATORY VALIDATION GATES PASSED — RELEASE APPROVED'
                  : 'RELEASE GATE LOCKED — COMPLETE ALL MANDATORY CHECKS'}
              </h3>
            </div>
          </div>
          <StatusBadge
            status={rg.ready_for_release ? 'passed' : 'warning'}
            label={rg.ready_for_release ? 'GATE OPEN (5/5)' : 'GATES PENDING'}
          />
        </div>

        {rg.gates.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-2.5 mt-4">
            {rg.gates.map((g) => (
              <div
                key={g.name}
                className={`p-2.5 rounded-xl border text-xs flex items-start gap-2 ${
                  g.passed
                    ? 'bg-[#00FF88]/5 border-[#00FF88]/30 text-slate-200'
                    : 'bg-slate-900/70 border-slate-800 text-slate-400'
                }`}
              >
                {g.passed ? (
                  <CheckCircle2 className="w-4 h-4 text-[#00FF88] shrink-0 mt-0.5" />
                ) : (
                  <XCircle className="w-4 h-4 text-[#FF3B6E] shrink-0 mt-0.5" />
                )}
                <div>
                  <div className="font-semibold text-white">{g.name}</div>
                  <div className="font-mono text-[11px] opacity-80">{g.detail}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </GlassCard>

      {/* Harbor Validation Summary Chart */}
      {summaryChartData.length > 0 && (
        <GlassCard>
          <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold mb-1">
            Harbor Reward Verification Summary (NOP = 0.0 vs ORACLE = 1.0)
          </div>
          <PlotlyChart
            height={250}
            data={summaryChartData}
            layout={{
              barmode: 'group',
              margin: { l: 44, r: 20, t: 16, b: 36 },
              yaxis: { range: [-0.15, 1.15], title: 'Reward' },
            }}
          />
        </GlassCard>
      )}

      {/* Five Independent Task Validation Cards */}
      {tasks.length === 0 ? (
        <GlassCard className="text-center py-12 text-slate-400">
          Generate 5 tasks and run ProofEngine before TrustGate validation.
        </GlassCard>
      ) : (
        <div className="space-y-4">
          {tasks.map((t) => {
            const tg = t.trustgate;
            return (
              <GlassCard key={t.task_id} glow={tg?.overall_passed ? 'green' : tg ? 'red' : 'none'}>
                <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded-lg bg-[#00D4FF]/15 text-[#00D4FF] font-mono text-xs font-bold">
                        {t.task_id}
                      </span>
                      <span className="text-xs font-mono text-[#A855F7]">{t.fingerprint.category}</span>
                      {tg && <StatusBadge status={tg.overall_passed ? 'passed' : 'failed'} />}
                    </div>
                    <h4 className="text-base font-bold text-white mt-1">{t.title}</h4>
                  </div>
                  <button
                    onClick={() => onRunOne(t.task_id)}
                    disabled={busy || !t.proof}
                    className="px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-[#00D4FF] border border-[#00D4FF]/30 disabled:opacity-40"
                  >
                    Validate {t.task_id}
                  </button>
                </div>

                {!tg ? (
                  <div className="py-6 text-xs text-slate-400">Awaiting TrustGate execution for {t.task_id}.</div>
                ) : (
                  <div className="space-y-4 mt-4">
                    <div className="text-[11px] font-mono text-slate-400 bg-slate-900/70 p-2.5 rounded-xl border border-slate-800">
                      {tg.harbor_note}
                    </div>

                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      {/* NOP Card */}
                      <div
                        className={`p-4 rounded-xl border ${
                          tg.nop.reward_matched
                            ? 'bg-[#00D4FF]/5 border-[#00D4FF]/35'
                            : 'bg-[#FF3B6E]/5 border-[#FF3B6E]/35'
                        }`}
                      >
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-xs font-mono font-bold text-[#00D4FF]">NOP VALIDATION PASS</span>
                          <StatusBadge status={tg.nop.reward_matched ? 'passed' : 'failed'} />
                        </div>
                        <div className="grid grid-cols-3 gap-2 text-xs font-mono mb-3">
                          <div className="p-2 rounded-lg bg-[#040919]">
                            <div className="text-[10px] text-slate-400">Expected</div>
                            <div className="text-white font-bold">0.0</div>
                          </div>
                          <div className="p-2 rounded-lg bg-[#040919]">
                            <div className="text-[10px] text-slate-400">Actual Reward</div>
                            <div className={tg.nop.reward_matched ? 'text-[#00FF88] font-bold' : 'text-[#FF3B6E] font-bold'}>
                              {tg.nop.actual_reward === null ? 'NULL' : tg.nop.actual_reward?.toFixed(1)}
                            </div>
                          </div>
                          <div className="p-2 rounded-lg bg-[#040919]">
                            <div className="text-[10px] text-slate-400">Duration</div>
                            <div className="text-white font-bold">{tg.nop.duration_seconds}s</div>
                          </div>
                        </div>
                        <div className="text-xs space-y-1 text-slate-300 font-mono">
                          <div>Feature tests: {tg.nop.feature_tests_failed} failed (expected absent) · {tg.nop.feature_tests_passed} passed</div>
                          <div>Regression tests: {tg.nop.regression_tests_passed} passed · {tg.nop.regression_tests_failed} failed</div>
                          <div>Environment: {tg.nop.environment_status} ({tg.nop.execution_backend})</div>
                        </div>
                        <details className="mt-2 text-xs">
                          <summary className="cursor-pointer text-[#00D4FF]">View NOP Execution Logs</summary>
                          <pre className="mt-2 p-2.5 rounded-lg bg-[#030713] text-[11px] font-mono text-slate-300 max-h-48 overflow-auto whitespace-pre-wrap">
                            {tg.nop.logs}
                          </pre>
                        </details>
                      </div>

                      {/* ORACLE Card */}
                      <div
                        className={`p-4 rounded-xl border ${
                          tg.oracle.reward_matched
                            ? 'bg-[#00FF88]/5 border-[#00FF88]/35'
                            : 'bg-[#FF3B6E]/5 border-[#FF3B6E]/35'
                        }`}
                      >
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-xs font-mono font-bold text-[#00FF88]">ORACLE VALIDATION PASS</span>
                          <StatusBadge status={tg.oracle.reward_matched ? 'passed' : 'failed'} />
                        </div>
                        <div className="grid grid-cols-3 gap-2 text-xs font-mono mb-3">
                          <div className="p-2 rounded-lg bg-[#040919]">
                            <div className="text-[10px] text-slate-400">Expected</div>
                            <div className="text-white font-bold">1.0</div>
                          </div>
                          <div className="p-2 rounded-lg bg-[#040919]">
                            <div className="text-[10px] text-slate-400">Actual Reward</div>
                            <div className={tg.oracle.reward_matched ? 'text-[#00FF88] font-bold' : 'text-[#FF3B6E] font-bold'}>
                              {tg.oracle.actual_reward === null ? 'NULL' : tg.oracle.actual_reward?.toFixed(1)}
                            </div>
                          </div>
                          <div className="p-2 rounded-lg bg-[#040919]">
                            <div className="text-[10px] text-slate-400">Duration</div>
                            <div className="text-white font-bold">{tg.oracle.duration_seconds}s</div>
                          </div>
                        </div>
                        <div className="text-xs space-y-1 text-slate-300 font-mono">
                          <div>Feature tests: {tg.oracle.feature_tests_passed} passed · {tg.oracle.feature_tests_failed} failed</div>
                          <div>Regression tests: {tg.oracle.regression_tests_passed} passed · {tg.oracle.regression_tests_failed} failed</div>
                          <div>Environment: {tg.oracle.environment_status} ({tg.oracle.execution_backend})</div>
                        </div>
                        <details className="mt-2 text-xs">
                          <summary className="cursor-pointer text-[#00FF88]">View ORACLE Execution Logs</summary>
                          <pre className="mt-2 p-2.5 rounded-lg bg-[#030713] text-[11px] font-mono text-slate-300 max-h-48 overflow-auto whitespace-pre-wrap">
                            {tg.oracle.logs}
                          </pre>
                        </details>
                      </div>
                    </div>
                  </div>
                )}
              </GlassCard>
            );
          })}
        </div>
      )}
    </div>
  );
};
