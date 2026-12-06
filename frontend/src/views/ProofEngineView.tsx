import React, { useEffect, useMemo, useState } from 'react';
import { Bug, FileDiff, FlaskConical, Play, Save } from 'lucide-react';
import { TaskSpec } from '../types';
import { PlotlyChart } from '../components/PlotlyChart';
import { GlassCard, SectionHeader, StatusBadge } from '../components/SharedUI';

const DiffViewer: React.FC<{ patch: string }> = ({ patch }) => (
  <pre className="p-4 rounded-xl bg-[#030713] border border-slate-800 text-xs font-mono max-h-96 overflow-auto whitespace-pre leading-relaxed">
    {patch.split('\n').map((line, i) => {
      const cls = line.startsWith('+') && !line.startsWith('+++')
        ? 'text-[#00FF88] bg-[#00FF88]/5'
        : line.startsWith('-') && !line.startsWith('---')
        ? 'text-[#FF3B6E] bg-[#FF3B6E]/5'
        : line.startsWith('@@')
        ? 'text-[#00D4FF]'
        : line.startsWith('diff --git')
        ? 'text-[#A855F7] font-bold'
        : 'text-slate-300';
      return (
        <div key={i} className={`${cls} px-1`}>
          {line || ' '}
        </div>
      );
    })}
  </pre>
);

export const ProofEngineView: React.FC<{
  tasks: TaskSpec[];
  busy: boolean;
  useLlm: boolean;
  onRunAll: (runMutations: boolean) => void;
  onRunOne: (taskId: string, runMutations: boolean) => void;
  onUpdateProof: (taskId: string, patch: string, testCode: string, runMutations: boolean) => void;
}> = ({ tasks, busy, useLlm, onRunAll, onRunOne, onUpdateProof }) => {
  const [selectedTaskId, setSelectedTaskId] = useState('task_001');
  const [runMutations, setRunMutations] = useState(true);
  const [editing, setEditing] = useState(false);
  const [patchDraft, setPatchDraft] = useState('');
  const [testDraft, setTestDraft] = useState('');

  const task = tasks.find((t) => t.task_id === selectedTaskId) || tasks[0];
  const proof = task?.proof;

  useEffect(() => {
    if (proof) {
      setPatchDraft(proof.reference_patch);
      setTestDraft(proof.feature_test_code);
    }
    setEditing(false);
  }, [task?.task_id, proof?.reference_patch, proof?.feature_test_code]);

  const testChartData = useMemo(() => {
    const built = tasks.filter((t) => t.proof);
    if (!built.length) return [];
    return [
      {
        x: built.map((t) => t.task_id),
        y: built.map((t) => t.proof?.feature_test_run.passed || 0),
        name: 'Feature Passed',
        type: 'bar',
        marker: { color: '#00FF88' },
      },
      {
        x: built.map((t) => t.task_id),
        y: built.map((t) => t.proof?.regression_test_run.passed || 0),
        name: 'Regression Passed',
        type: 'bar',
        marker: { color: '#00D4FF' },
      },
      {
        x: built.map((t) => t.task_id),
        y: built.map((t) => (t.proof?.feature_test_run.failed || 0) + (t.proof?.regression_test_run.failed || 0)),
        name: 'Failed',
        type: 'bar',
        marker: { color: '#FF3B6E' },
      },
    ];
  }, [tasks]);

  const mutationChartData = useMemo(() => {
    const built = tasks.filter((t) => t.proof && t.proof.non_equivalent_mutants > 0);
    if (!built.length) return [];
    return [
      {
        x: built.map((t) => t.task_id),
        y: built.map((t) => t.proof?.killed_mutants || 0),
        name: 'Killed Mutants',
        type: 'bar',
        marker: { color: '#00FF88' },
      },
      {
        x: built.map((t) => t.task_id),
        y: built.map((t) => (t.proof?.non_equivalent_mutants || 0) - (t.proof?.killed_mutants || 0)),
        name: 'Survived Mutants',
        type: 'bar',
        marker: { color: '#FF3B6E' },
      },
    ];
  }, [tasks]);

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<FlaskConical className="w-6 h-6" />}
        eyebrow="Module 04 · Reference Implementation, Traceability & Mutation Proof"
        title="ProofEngine Workspace"
        description="Build isolated reference patches at the exact base commit, execute feature and regression tests, verify requirement traceability, and run AST mutation testing."
        actions={
          <>
            <label className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900/80 border border-slate-700/70 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={runMutations}
                onChange={(e) => setRunMutations(e.target.checked)}
                className="accent-[#00FF88]"
              />
              <span>Run AST Mutation Testing</span>
            </label>
            <button
              onClick={() => onRunAll(runMutations)}
              disabled={busy || tasks.length !== 5}
              className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90 disabled:opacity-40 flex items-center gap-2"
            >
              <Play className="w-4 h-4 fill-current" />
              {useLlm ? 'Implement & Prove All 5 Tasks' : 'Build & Prove All 5 (Deterministic)'}
            </button>
          </>
        }
      />

      {tasks.length === 0 ? (
        <GlassCard className="text-center py-12 text-slate-400">
          Select 5 distinct tasks in BehaviorSpace before running ProofEngine.
        </GlassCard>
      ) : (
        <>
          {/* Summary Charts */}
          {(testChartData.length > 0 || mutationChartData.length > 0) && (
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
              <GlassCard>
                <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold mb-1">
                  Test Execution Summary
                </div>
                <PlotlyChart
                  height={250}
                  data={testChartData}
                  layout={{ barmode: 'group', margin: { l: 40, r: 16, t: 16, b: 36 } }}
                />
              </GlassCard>
              <GlassCard>
                <div className="text-[11px] uppercase tracking-[0.16em] text-[#00FF88] font-semibold mb-1">
                  AST Mutation Testing Fault-Detection
                </div>
                {mutationChartData.length > 0 ? (
                  <PlotlyChart
                    height={250}
                    data={mutationChartData}
                    layout={{ barmode: 'stack', margin: { l: 40, r: 16, t: 16, b: 36 } }}
                  />
                ) : (
                  <div className="h-[250px] flex items-center justify-center text-xs text-slate-500">
                    Run AST Mutation Testing to populate mutant kill metrics.
                  </div>
                )}
              </GlassCard>
            </div>
          )}

          {/* Task Tabs */}
          <div className="flex flex-wrap gap-2">
            {tasks.map((t) => (
              <button
                key={t.task_id}
                onClick={() => setSelectedTaskId(t.task_id)}
                className={`px-3.5 py-2 rounded-xl text-xs font-mono font-semibold flex items-center gap-2 border ${
                  task?.task_id === t.task_id
                    ? 'bg-[#00D4FF]/20 border-[#00D4FF] text-[#00D4FF]'
                    : 'bg-slate-900/70 border-slate-800 text-slate-300'
                }`}
              >
                <span>{t.task_id}</span>
                <StatusBadge status={t.proof?.status || 'idle'} />
              </button>
            ))}
          </div>

          {task && (
            <GlassCard glow={proof?.status === 'passed' ? 'green' : proof?.status === 'failed' ? 'red' : 'none'}>
              <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-800">
                <div>
                  <div className="text-xs font-mono text-[#A855F7]">
                    {task.task_id} · {task.fingerprint.category} · Base {task.base_commit.slice(0, 10)}
                  </div>
                  <h3 className="text-lg font-bold text-white mt-0.5">{task.title}</h3>
                </div>
                <div className="flex items-center gap-2">
                  {proof && (
                    <button
                      onClick={() => setEditing(!editing)}
                      className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
                    >
                      {editing ? 'Cancel Edit' : 'Edit Patch & Tests'}
                    </button>
                  )}
                  <button
                    onClick={() => onRunOne(task.task_id, runMutations)}
                    disabled={busy}
                    className="px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90 disabled:opacity-40"
                  >
                    Re-Build {task.task_id}
                  </button>
                </div>
              </div>

              {!proof ? (
                <div className="py-10 text-center text-sm text-slate-400">
                  ProofEngine has not been executed for {task.task_id} yet.
                </div>
              ) : editing ? (
                <div className="space-y-4 mt-4">
                  <div>
                    <label className="text-xs font-mono text-[#00D4FF]">Reference Patch (git unified diff)</label>
                    <textarea
                      value={patchDraft}
                      onChange={(e) => setPatchDraft(e.target.value)}
                      rows={10}
                      className="mt-1 w-full p-3 rounded-xl bg-[#030713] border border-slate-700 text-xs font-mono text-slate-200"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-mono text-[#00FF88]">Feature Tests ({proof.feature_test_file})</label>
                    <textarea
                      value={testDraft}
                      onChange={(e) => setTestDraft(e.target.value)}
                      rows={10}
                      className="mt-1 w-full p-3 rounded-xl bg-[#030713] border border-slate-700 text-xs font-mono text-slate-200"
                    />
                  </div>
                  <button
                    onClick={() => onUpdateProof(task.task_id, patchDraft, testDraft, runMutations)}
                    disabled={busy}
                    className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00FF88] text-slate-950 flex items-center gap-2"
                  >
                    <Save className="w-4 h-4" />
                    Apply Edited Patch & Re-Verify
                  </button>
                </div>
              ) : (
                <div className="space-y-5 mt-4">
                  {/* Metrics Row */}
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                    <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                      <div className="text-[10px] uppercase text-slate-400">Fresh Patch Check</div>
                      <div className={`text-sm font-mono font-bold mt-0.5 ${proof.patch_applies_cleanly ? 'text-[#00FF88]' : 'text-[#FF3B6E]'}`}>
                        {proof.patch_applies_cleanly ? 'CLEAN APPLY' : 'CONFLICT'}
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                      <div className="text-[10px] uppercase text-slate-400">Feature Tests</div>
                      <div className="text-sm font-mono font-bold text-[#00FF88] mt-0.5">
                        {proof.feature_test_run.passed}/{proof.feature_test_run.total} passed
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                      <div className="text-[10px] uppercase text-slate-400">Regression Tests</div>
                      <div className="text-sm font-mono font-bold text-[#00D4FF] mt-0.5">
                        {proof.regression_test_run.passed}/{proof.regression_test_run.total} passed
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                      <div className="text-[10px] uppercase text-slate-400">Mutation Score</div>
                      <div className="text-sm font-mono font-bold text-[#A855F7] mt-0.5">
                        {proof.mutation_score != null ? `${proof.mutation_score}% (${proof.killed_mutants}/${proof.non_equivalent_mutants})` : 'Skipped'}
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                      <div className="text-[10px] uppercase text-slate-400">Duration</div>
                      <div className="text-sm font-mono font-bold text-white mt-0.5">{proof.duration_seconds}s</div>
                    </div>
                  </div>

                  {/* Changed Files + Git Diff */}
                  <div>
                    <div className="flex items-center justify-between mb-2">
                      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#00D4FF]">
                        <FileDiff className="w-4 h-4" />
                        Reference Patch ({proof.changed_files.join(', ')})
                      </div>
                      <span className="text-[11px] font-mono text-slate-400">{proof.patch_apply_log}</span>
                    </div>
                    <DiffViewer patch={proof.reference_patch} />
                  </div>

                  {/* Traceability Matrix */}
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-wider text-[#00D4FF] mb-2">
                      Requirement-to-Test Traceability Matrix
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-xs text-left border-collapse">
                        <thead>
                          <tr className="border-b border-slate-800 text-slate-400 font-mono">
                            <th className="py-2 px-3">Req ID</th>
                            <th className="py-2 px-3">Acceptance Criterion</th>
                            <th className="py-2 px-3">Mapped Executable Tests</th>
                            <th className="py-2 px-3">Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {proof.traceability.map((tr) => (
                            <tr key={tr.requirement_id} className="border-b border-slate-800/60">
                              <td className="py-2 px-3 font-mono text-[#A855F7]">{tr.requirement_id}</td>
                              <td className="py-2 px-3 text-slate-200">{tr.requirement_text}</td>
                              <td className="py-2 px-3 font-mono text-[#00D4FF]">{tr.test_ids.join(', ')}</td>
                              <td className="py-2 px-3">
                                <StatusBadge status={tr.status} />
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Mutation Testing Details */}
                  {proof.mutants.length > 0 && (
                    <div>
                      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#00FF88] mb-2">
                        <Bug className="w-4 h-4" />
                        AST Mutation Testing Evidence ({proof.killed_mutants}/{proof.non_equivalent_mutants} Killed)
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        {proof.mutants.map((m) => (
                          <div key={m.mutant_id} className="p-3 rounded-xl bg-[#040919] border border-slate-800 text-xs">
                            <div className="flex items-center justify-between">
                              <span className="font-mono font-bold text-[#00D4FF]">
                                {m.mutant_id} · {m.mutation_type} ({m.file_path}:L{m.line_number})
                              </span>
                              <StatusBadge status={m.status} />
                            </div>
                            <div className="mt-2 font-mono text-[11px] text-[#FF3B6E]">- {m.original_code}</div>
                            <div className="font-mono text-[11px] text-[#00FF88]">+ {m.mutated_code}</div>
                            <div className="mt-1.5 text-[11px] font-mono text-slate-400">
                              Detected by: {m.detecting_tests.join(', ') || 'None (survived)'} ({m.duration_ms.toFixed(0)}ms)
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Feature Test Code Preview */}
                  <details className="text-xs">
                    <summary className="cursor-pointer text-[#00D4FF] font-semibold">
                      Inspect Feature Tests ({proof.feature_test_file}) & Raw Execution Logs
                    </summary>
                    <pre className="mt-2 p-3 rounded-xl bg-[#030713] border border-slate-800 font-mono text-slate-300 overflow-auto max-h-72">
                      {proof.feature_test_code}
                    </pre>
                    <pre className="mt-2 p-3 rounded-xl bg-[#030713] border border-slate-800 font-mono text-slate-400 overflow-auto max-h-56">
                      {proof.feature_test_run.stdout}
                    </pre>
                  </details>
                </div>
              )}
            </GlassCard>
          )}
        </>
      )}
    </div>
  );
};
