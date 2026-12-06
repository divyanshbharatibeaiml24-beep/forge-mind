import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Cpu,
  Download,
  FileCheck2,
  FileText,
  FolderOpen,
  KeyRound,
  Package,
  RefreshCw,
  Settings as SettingsIcon,
  Shield,
  Trash2,
  XCircle,
} from 'lucide-react';
import { api } from '../api';
import { PipelineState, TaskSpec } from '../types';
import { ConfirmModal, GlassCard, SectionHeader, StatusBadge } from '../components/SharedUI';

export const TaskPackagesView: React.FC<{
  tasks: TaskSpec[];
}> = ({ tasks }) => {
  const [selectedTaskId, setSelectedTaskId] = useState('task_001');
  const [files, setFiles] = useState<Array<{ path: string; size: number }>>([]);
  const [selectedPath, setSelectedPath] = useState('instruction.md');
  const [fileContent, setFileContent] = useState('');
  const [err, setErr] = useState('');

  const task = tasks.find((t) => t.task_id === selectedTaskId) || tasks[0];

  useEffect(() => {
    if (!task) return;
    setErr('');
    api
      .listPackageFiles(task.task_id)
      .then((res) => {
        setFiles(res.files);
        const first = res.files.find((f) => f.path === 'instruction.md')?.path || res.files[0]?.path || '';
        if (first) {
          setSelectedPath(first);
          api.readPackageFile(task.task_id, first).then((r) => setFileContent(r.content));
        }
      })
      .catch((e) => {
        setFiles([]);
        setFileContent('');
        setErr(e.message);
      });
  }, [task?.task_id, task?.trustgate?.package_complete]);

  const openFile = async (p: string) => {
    if (!task) return;
    setSelectedPath(p);
    const res = await api.readPackageFile(task.task_id, p);
    setFileContent(res.content);
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<Package className="w-6 h-6" />}
        eyebrow="Harbor 0.25.x Package Explorer"
        title="Task Packages"
        description="Inspect generated instruction.md, solution/reference.patch, tests/, environment/Dockerfile, and task.toml artifacts, verify completeness, and download ZIP bundles."
        actions={
          <a
            href="/api/packages/download-all"
            className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90 flex items-center gap-2"
          >
            <Download className="w-4 h-4" />
            Download All 5 Harbor Packages (.zip)
          </a>
        }
      />

      {tasks.length === 0 ? (
        <GlassCard className="text-center py-12 text-slate-400">
          No task packages generated yet. Run BehaviorSpace, ProofEngine, and TrustGate first.
        </GlassCard>
      ) : (
        <>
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
                <StatusBadge status={t.trustgate?.package_complete ? 'passed' : 'idle'} />
              </button>
            ))}
          </div>

          {task && (
            <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
              {/* Left: Structure + Completeness Checks */}
              <div className="space-y-4">
                <GlassCard>
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#00D4FF]">
                      <FolderOpen className="w-4 h-4" />
                      {task.task_id}/ Structure
                    </div>
                    <a
                      href={`/api/packages/${task.task_id}/download`}
                      className="text-xs font-mono text-[#00FF88] hover:underline flex items-center gap-1"
                    >
                      <Download className="w-3.5 h-3.5" />
                      .zip
                    </a>
                  </div>
                  {err ? (
                    <div className="text-xs text-amber-400 font-mono">{err}</div>
                  ) : (
                    <div className="space-y-1">
                      {files.map((f) => (
                        <button
                          key={f.path}
                          onClick={() => openFile(f.path)}
                          className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs font-mono flex items-center justify-between ${
                            selectedPath === f.path
                              ? 'bg-[#00D4FF]/20 text-[#00D4FF] border border-[#00D4FF]/40'
                              : 'text-slate-300 hover:bg-slate-800/70'
                          }`}
                        >
                          <span className="truncate">{f.path}</span>
                          <span className="text-[10px] text-slate-500 ml-2">{f.size}B</span>
                        </button>
                      ))}
                    </div>
                  )}
                </GlassCard>

                {task.trustgate && (
                  <GlassCard>
                    <div className="text-xs font-semibold uppercase tracking-wider text-[#00FF88] mb-2">
                      Package Completeness Checks
                    </div>
                    <div className="space-y-2">
                      {task.trustgate.package_checks.map((chk) => (
                        <div key={chk.name} className="p-2 rounded-lg bg-slate-900/70 border border-slate-800 text-xs flex items-start gap-2">
                          {chk.passed ? (
                            <CheckCircle2 className="w-4 h-4 text-[#00FF88] shrink-0 mt-0.5" />
                          ) : (
                            <XCircle className="w-4 h-4 text-[#FF3B6E] shrink-0 mt-0.5" />
                          )}
                          <div>
                            <div className="font-semibold text-white">{chk.name}</div>
                            <div className="text-[11px] font-mono text-slate-400">{chk.detail}</div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </GlassCard>
                )}
              </div>

              {/* Right: File Preview */}
              <GlassCard className="xl:col-span-2">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2 text-xs font-mono text-[#00D4FF]">
                    <FileText className="w-4 h-4" />
                    <span>{task.task_id}/{selectedPath}</span>
                  </div>
                </div>
                <pre className="p-4 rounded-xl bg-[#030713] border border-slate-800 text-xs font-mono text-slate-200 max-h-[540px] overflow-auto whitespace-pre-wrap">
                  {fileContent || '// Select a package file on the left to inspect its contents.'}
                </pre>
              </GlassCard>
            </div>
          )}
        </>
      )}
    </div>
  );
};

export const EvidenceReportsView: React.FC<{
  state: PipelineState;
}> = ({ state }) => {
  const [bundle, setBundle] = useState<any>(null);

  const loadBundle = () => {
    api.getEvidenceReport().then(setBundle).catch(() => {});
  };

  useEffect(() => {
    loadBundle();
  }, [state.updated_at]);

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<FileCheck2 className="w-6 h-6" />}
        eyebrow="Auditability & Reproducibility Ledger"
        title="Evidence & Reports"
        description="Complete provenance trail, baseline logs, novelty checks, task-diversity scores, patches, mutation results, Harbor logs, SHA-256 hashes, and exportable reports."
        actions={
          <>
            <button
              onClick={loadBundle}
              className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              Refresh Evidence
            </button>
            <a
              href="/api/reports/download/json"
              className="px-4 py-2 rounded-xl text-sm font-semibold border border-[#00D4FF]/50 bg-[#00D4FF]/15 text-[#00D4FF] hover:bg-[#00D4FF]/25 flex items-center gap-2"
            >
              <Download className="w-4 h-4" />
              Download JSON
            </a>
            <a
              href="/api/reports/download/pdf"
              className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00FF88] text-slate-950 hover:bg-[#00FF88]/90 flex items-center gap-2"
            >
              <Download className="w-4 h-4" />
              Download PDF Report
            </a>
          </>
        }
      />

      {bundle && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <GlassCard glow="violet">
              <div className="text-[11px] uppercase tracking-wider text-[#A855F7] font-semibold">Provenance & Environment</div>
              <div className="mt-2 space-y-1 text-xs font-mono text-slate-300">
                <div>Repo: {bundle.provenance?.repository_name || 'N/A'}</div>
                <div className="truncate">Commit: {bundle.provenance?.base_commit || 'N/A'}</div>
                <div>Python: {bundle.environment?.python_version}</div>
                <div>Active Model: {bundle.environment?.active_model}</div>
                <div>Generated: {bundle.generated_at}</div>
              </div>
            </GlassCard>

            <GlassCard glow="cyan">
              <div className="text-[11px] uppercase tracking-wider text-[#00D4FF] font-semibold">Validation Metrics</div>
              <div className="mt-2 space-y-1 text-xs font-mono text-slate-300">
                <div>Baseline: {bundle.baseline_results?.status || 'idle'} ({bundle.baseline_results?.passed_count ?? 0} passed)</div>
                <div>Diversity Mean: {bundle.diversity_analysis?.mean_diversity ?? 'N/A'}</div>
                <div>NOP Validated: {bundle.kpis?.nop_passed ?? 0} / 5</div>
                <div>ORACLE Validated: {bundle.kpis?.oracle_passed ?? 0} / 5</div>
                <div>Avg Mutation Score: {bundle.kpis?.avg_mutation_score ?? 'N/A'}%</div>
              </div>
            </GlassCard>

            <GlassCard glow={bundle.release_gate?.ready_for_release ? 'green' : 'amber'}>
              <div className="text-[11px] uppercase tracking-wider text-[#00FF88] font-semibold">Release & Corrections</div>
              <div className="mt-2 space-y-1 text-xs font-mono text-slate-300">
                <div>Release Ready: {String(bundle.release_gate?.ready_for_release)}</div>
                <div>Artifact Hashes: {Object.keys(bundle.artifact_hashes || {}).length} files</div>
                <div>Manual Corrections: {(bundle.manual_corrections || []).length}</div>
              </div>
            </GlassCard>
          </div>

          {/* Per-Task Summary Table */}
          <GlassCard>
            <div className="text-[11px] uppercase tracking-wider text-[#00D4FF] font-semibold mb-3">
              Task Validation Matrix
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse font-mono">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-400">
                    <th className="py-2 px-3">Task</th>
                    <th className="py-2 px-3">Category</th>
                    <th className="py-2 px-3">Source</th>
                    <th className="py-2 px-3">Feature Tests</th>
                    <th className="py-2 px-3">Regression</th>
                    <th className="py-2 px-3">Mutation</th>
                    <th className="py-2 px-3">NOP</th>
                    <th className="py-2 px-3">ORACLE</th>
                  </tr>
                </thead>
                <tbody>
                  {(bundle.tasks || []).map((t: any) => (
                    <tr key={t.task_id} className="border-b border-slate-800/60">
                      <td className="py-2 px-3 text-[#00D4FF] font-bold">{t.task_id}</td>
                      <td className="py-2 px-3 text-[#A855F7]">{t.category}</td>
                      <td className="py-2 px-3 text-slate-300">{t.proof?.generation_source || '-'}</td>
                      <td className="py-2 px-3 text-[#00FF88]">{t.proof?.feature_tests || '-'}</td>
                      <td className="py-2 px-3 text-slate-200">{t.proof?.regression_tests || '-'}</td>
                      <td className="py-2 px-3 text-slate-200">{t.proof?.mutation_score != null ? `${t.proof.mutation_score}%` : '-'}</td>
                      <td className="py-2 px-3">{t.trustgate?.nop_reward ?? '-'}</td>
                      <td className="py-2 px-3">{t.trustgate?.oracle_reward ?? '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </GlassCard>

          {/* Artifact SHA-256 Hashes */}
          <GlassCard>
            <div className="text-[11px] uppercase tracking-wider text-[#A855F7] font-semibold mb-3">
              Cryptographic SHA-256 Artifact Hashes
            </div>
            <div className="max-h-72 overflow-y-auto space-y-1.5 font-mono text-xs">
              {Object.entries(bundle.artifact_hashes || {}).map(([path, hash]) => (
                <div key={path} className="flex flex-col sm:flex-row sm:items-center justify-between p-2 rounded-lg bg-[#040919] border border-slate-800 gap-2">
                  <span className="text-slate-200 truncate">{path}</span>
                  <span className="text-[#A855F7] text-[11px] shrink-0">{String(hash)}</span>
                </div>
              ))}
            </div>
          </GlassCard>
        </>
      )}
    </div>
  );
};

export const SettingsView: React.FC<{
  onRefresh: () => void;
  onToast: (type: 'success' | 'error' | 'warning' | 'info', title: string, msg?: string) => void;
}> = ({ onRefresh, onToast }) => {
  const [settings, setSettings] = useState<any>(null);
  const [apiKey, setApiKey] = useState('');
  const [model, setModel] = useState('meta/llama-3.3-70b-instruct');
  const [temperature, setTemperature] = useState(0.2);
  const [maxTokens, setMaxTokens] = useState(4096);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<any>(null);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);

  const loadSettings = async () => {
    const s = await api.getNvidiaSettings();
    setSettings(s);
    setModel(s.model);
    setTemperature(s.temperature);
    setMaxTokens(s.max_tokens);
  };

  useEffect(() => {
    loadSettings();
  }, []);

  const saveSettings = async () => {
    try {
      const payload: any = { model, temperature, max_tokens: maxTokens };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      const updated = await api.updateNvidiaSettings(payload);
      setSettings(updated);
      setApiKey('');
      onRefresh();
      onToast('success', 'NVIDIA Settings Saved', `Active model: ${updated.model}`);
    } catch (e: any) {
      onToast('error', 'Failed to save settings', e.message);
    }
  };

  const clearKey = async () => {
    const updated = await api.updateNvidiaSettings({ api_key: '' });
    setSettings(updated);
    setApiKey('');
    onRefresh();
    onToast('warning', 'NVIDIA API Key Cleared', 'Pipeline will use deterministic local synthesis.');
  };

  const runTest = async () => {
    setTesting(true);
    try {
      const res = await api.testNvidiaConnection();
      setTestResult(res);
      setSettings(res.settings);
      onRefresh();
      onToast(res.ok ? 'success' : 'warning', res.ok ? 'NVIDIA API Connected' : 'Connection Check Failed', res.detail);
    } catch (e: any) {
      onToast('error', 'Test Error', e.message);
    } finally {
      setTesting(false);
    }
  };

  const handleReset = async () => {
    setConfirmResetOpen(false);
    await api.resetWorkspace();
    onRefresh();
    onToast('warning', 'Workspace Reset', 'Pipeline state cleared.');
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<SettingsIcon className="w-6 h-6" />}
        eyebrow="Model & Security Configuration"
        title="Settings & NVIDIA NIM Integration"
        description="Configure NVIDIA NIM credentials securely in backend memory (never embedded into generated Harbor packages, Dockerfiles, or logs)."
      />

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <GlassCard glow={settings?.verified ? 'green' : 'cyan'}>
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#00D4FF]">
              <KeyRound className="w-4 h-4" />
              NVIDIA Model Configuration
            </div>
            <StatusBadge
              status={settings?.verified ? 'verified' : settings?.is_configured ? 'warning' : 'idle'}
              label={settings?.status_detail || 'Loading'}
            />
          </div>

          <div className="space-y-4">
            <div>
              <label className="text-xs font-medium text-slate-300">
                NVIDIA API Key {settings?.api_key_masked && <span className="font-mono text-[#A855F7]">(Active: {settings.api_key_masked})</span>}
              </label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={settings?.is_configured ? 'Enter new nvapi-... key to replace' : 'nvapi-...'}
                className="mt-1 w-full px-3.5 py-2.5 rounded-xl bg-[#040919] border border-slate-700 focus:border-[#00D4FF] outline-none text-sm font-mono text-slate-100"
              />
            </div>

            <div>
              <label className="text-xs font-medium text-slate-300">NVIDIA NIM Model</label>
              <select
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="mt-1 w-full px-3.5 py-2.5 rounded-xl bg-[#040919] border border-slate-700 text-sm font-mono text-slate-100"
              >
                {(settings?.available_models || [model]).map((m: string) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <div className="flex justify-between text-xs text-slate-300">
                  <span>Temperature</span>
                  <span className="font-mono text-[#00D4FF]">{temperature}</span>
                </div>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={temperature}
                  onChange={(e) => setTemperature(parseFloat(e.target.value))}
                  className="w-full accent-[#00D4FF] mt-1"
                />
              </div>
              <div>
                <div className="flex justify-between text-xs text-slate-300">
                  <span>Max Tokens</span>
                  <span className="font-mono text-[#A855F7]">{maxTokens}</span>
                </div>
                <input
                  type="range"
                  min="1024"
                  max="8192"
                  step="512"
                  value={maxTokens}
                  onChange={(e) => setMaxTokens(parseInt(e.target.value, 10))}
                  className="w-full accent-[#A855F7] mt-1"
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-2.5 pt-2">
              <button
                onClick={saveSettings}
                className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90"
              >
                Save Credentials & Model
              </button>
              <button
                onClick={runTest}
                disabled={testing}
                className="px-4 py-2 rounded-xl text-sm font-semibold border border-[#00FF88]/50 bg-[#00FF88]/15 text-[#00FF88] hover:bg-[#00FF88]/25 disabled:opacity-50 flex items-center gap-2"
              >
                <Cpu className="w-4 h-4" />
                {testing ? 'Testing...' : 'Test NVIDIA Connection'}
              </button>
              {settings?.is_configured && (
                <button
                  onClick={clearKey}
                  className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-slate-800 text-slate-300 hover:bg-slate-700"
                >
                  Clear Key
                </button>
              )}
            </div>

            {testResult && (
              <div className="p-3.5 rounded-xl bg-[#030713] border border-slate-800 text-xs font-mono space-y-1">
                <div className={testResult.ok ? 'text-[#00FF88]' : 'text-[#FF3B6E]'}>
                  Status: {testResult.status_code ?? 'ERR'} · {testResult.detail}
                </div>
                <div className="text-slate-400">
                  Latency: {testResult.latency_ms ?? '-'} ms · Tokens:{' '}
                  {testResult.tokens
                    ? `${testResult.tokens.prompt_tokens} prompt / ${testResult.tokens.completion_tokens} completion (${testResult.tokens.total_tokens} total)`
                    : 'N/A'}
                </div>
              </div>
            )}
          </div>
        </GlassCard>

        <div className="space-y-6">
          <GlassCard>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#00FF88] mb-3">
              <Shield className="w-4 h-4" />
              Deterministic Guardrails & Security Policy
            </div>
            <ul className="space-y-2 text-xs text-slate-300">
              <li>• All LLM-generated feature proposals are checked against source, API, doc, test, and Git history by the deterministic Novelty Validator.</li>
              <li>• Reference patches are verified via <code className="text-[#00D4FF]">git apply --check</code> on a fresh base-commit checkout and tested with real <code className="text-[#00D4FF]">pytest</code> and AST mutations.</li>
              <li>• API credentials remain strictly in backend process memory and are never written into <code className="text-[#A855F7]">generated_tasks/</code>, <code className="text-[#A855F7]">Dockerfile</code>, or <code className="text-[#A855F7]">task.toml</code>.</li>
            </ul>
          </GlassCard>

          <GlassCard glow="red">
            <div className="text-xs font-semibold uppercase tracking-wider text-[#FF3B6E] mb-2">
              Workspace Recovery & Reset
            </div>
            <p className="text-xs text-slate-400 mb-4">
              Reset pipeline state if you need to clear a blocked run and start cleanly with a new repository.
            </p>
            <button
              onClick={() => setConfirmResetOpen(true)}
              className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#FF3B6E]/20 text-[#FF3B6E] border border-[#FF3B6E]/40 hover:bg-[#FF3B6E]/30 flex items-center gap-2"
            >
              <Trash2 className="w-4 h-4" />
              Reset Pipeline State
            </button>
          </GlassCard>
        </div>
      </div>

      <ConfirmModal
        open={confirmResetOpen}
        title="Reset FORGE-MIND Workspace?"
        description="This clears the active repository pointer, analysis state, candidates, and task validation status from memory and state storage."
        confirmLabel="Yes, Reset Workspace"
        danger
        onConfirm={handleReset}
        onCancel={() => setConfirmResetOpen(false)}
      />
    </div>
  );
};
