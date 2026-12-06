import React, { useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  FileArchive,
  GitBranch,
  GitCommit,
  Play,
  UploadCloud,
} from 'lucide-react';
import { RepositoryRecord } from '../types';
import { GlassCard, SectionHeader, StatusBadge } from '../components/SharedUI';

export const RepoManagerView: React.FC<{
  repo?: RepositoryRecord | null;
  busy: boolean;
  onClone: (url: string, ref?: string) => void;
  onUploadZip: (file: File) => void;
  onLoadSample: () => void;
  onCheckout: (ref: string) => void;
  onRunBaseline: () => void;
  onToast: (type: 'success' | 'error' | 'info', title: string, msg?: string) => void;
}> = ({ repo, busy, onClone, onUploadZip, onLoadSample, onCheckout, onRunBaseline, onToast }) => {
  const [urlInput, setUrlInput] = useState('https://github.com/pallets/click');
  const [refInput, setRefInput] = useState('');
  const [selectedRef, setSelectedRef] = useState('');
  const [dragActive, setDragActive] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(false);
    const f = e.dataTransfer.files?.[0];
    if (f) onUploadZip(f);
  };

  const copySha = () => {
    if (!repo?.base_commit) return;
    navigator.clipboard.writeText(repo.base_commit);
    onToast('info', 'Copied 40-character Commit SHA', repo.base_commit);
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<GitBranch className="w-6 h-6" />}
        eyebrow="Step 1 · Provenance & Baseline Gate"
        title="Repository Manager"
        description="Acquire an approved GitHub repository or upload a ZIP snapshot, verify its 40-character base commit SHA, inspect dependencies, and run baseline tests."
        actions={
          <button
            onClick={onLoadSample}
            disabled={busy}
            className="px-4 py-2 rounded-xl text-sm font-semibold border border-[#A855F7]/50 bg-[#A855F7]/15 text-[#d8b4fe] hover:bg-[#A855F7]/25 disabled:opacity-50"
          >
            Load Sample Python CLI Repo (Offline Ready)
          </button>
        }
      />

      {/* Dual Acquisition Cards: GitHub Clone & ZIP Upload */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard>
          <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold mb-2">
            GitHub / Git Repository URL
          </div>
          <p className="text-xs text-slate-400 mb-4">
            Recommended approved targets: <code className="text-[#00D4FF]">pallets/click</code>,{' '}
            <code className="text-[#00D4FF]">colinhacks/zod</code>,{' '}
            <code className="text-[#00D4FF]">open-source-parsers/jsoncpp</code>
          </p>
          <div className="space-y-3">
            <div>
              <label className="text-xs font-medium text-slate-300">Repository URL or Local Git Path</label>
              <input
                type="text"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder="https://github.com/pallets/click"
                className="mt-1 w-full px-3.5 py-2.5 rounded-xl bg-[#040919] border border-slate-700/80 focus:border-[#00D4FF] outline-none text-sm font-mono text-slate-100"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-300">Branch, Tag, or Commit SHA (optional)</label>
              <input
                type="text"
                value={refInput}
                onChange={(e) => setRefInput(e.target.value)}
                placeholder="main / 8.1.8 / full-40-char-sha"
                className="mt-1 w-full px-3.5 py-2.5 rounded-xl bg-[#040919] border border-slate-700/80 focus:border-[#00D4FF] outline-none text-sm font-mono text-slate-100"
              />
            </div>
            <div className="flex flex-wrap gap-2 pt-1">
              {['pallets/click', 'colinhacks/zod', 'open-source-parsers/jsoncpp'].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setUrlInput(`https://github.com/${preset}`)}
                  className="px-2.5 py-1 rounded-lg text-[11px] font-mono bg-slate-800/80 hover:bg-slate-700 text-slate-300 border border-slate-700"
                >
                  {preset}
                </button>
              ))}
            </div>
            <button
              onClick={() => onClone(urlInput, refInput)}
              disabled={busy || !urlInput.trim()}
              className="w-full mt-2 py-2.5 rounded-xl bg-[#00D4FF] text-slate-950 font-semibold text-sm hover:bg-[#00D4FF]/90 disabled:opacity-40"
            >
              Clone & Verify Commit Provenance
            </button>
          </div>
        </GlassCard>

        <GlassCard>
          <div className="text-[11px] uppercase tracking-[0.16em] text-[#FFA500] font-semibold mb-2">
            Manual ZIP Archive Upload
          </div>
          <p className="text-xs text-slate-400 mb-4">
            Drag and drop a repository <code className="text-amber-300">.zip</code> snapshot. Note: ZIP uploads without verified upstream Git history trigger a provenance warning.
          </p>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => fileRef.current?.click()}
            className={`h-48 rounded-2xl border-2 border-dashed flex flex-col items-center justify-center cursor-pointer transition ${
              dragActive
                ? 'border-[#00D4FF] bg-[#00D4FF]/10'
                : 'border-slate-700 hover:border-[#00D4FF]/60 bg-[#040919]/60'
            }`}
          >
            <UploadCloud className="w-10 h-10 text-[#00D4FF] mb-2" />
            <div className="text-sm font-semibold text-slate-200">Drop repository .zip here or click to browse</div>
            <div className="text-xs text-slate-500 mt-1 font-mono">Safe extraction · Auto language & test detection</div>
            <input
              ref={fileRef}
              type="file"
              accept=".zip"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) onUploadZip(f);
              }}
            />
          </div>
        </GlassCard>
      </div>

      {/* Active Repository Provenance & Baseline Panel */}
      {repo && (
        <>
          {repo.provenance_warning && (
            <div className="rounded-2xl p-4 bg-[#FFA500]/10 border border-[#FFA500]/45 flex items-start gap-3">
              <AlertTriangle className="w-5 h-5 text-[#FFA500] shrink-0 mt-0.5" />
              <div>
                <div className="text-sm font-bold text-[#FFA500]">Unverified ZIP Commit Provenance</div>
                <p className="text-xs text-amber-200/90 mt-0.5">{repo.provenance_warning}</p>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            <GlassCard className="xl:col-span-2" glow={repo.commit_provenance_verified ? 'cyan' : 'amber'}>
              <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                <div>
                  <div className="text-[11px] uppercase tracking-[0.16em] text-[#A855F7] font-semibold">
                    Verified Repository Fingerprint
                  </div>
                  <h3 className="text-xl font-bold text-white flex items-center gap-2 mt-0.5">
                    <FileArchive className="w-5 h-5 text-[#00D4FF]" />
                    {repo.repository_name}
                  </h3>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge
                    status={repo.commit_provenance_verified ? 'verified' : 'warning'}
                    label={repo.commit_provenance_verified ? 'PROVENANCE VERIFIED' : 'ZIP UNVERIFIED'}
                  />
                  <StatusBadge
                    status={repo.working_tree_clean ? 'passed' : 'failed'}
                    label={repo.working_tree_clean ? 'CLEAN TREE' : 'DIRTY TREE'}
                  />
                </div>
              </div>

              <div className="p-3 rounded-xl bg-[#030713] border border-[#A855F7]/35 flex items-center justify-between gap-3 mb-4">
                <div className="min-w-0">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">
                    Full 40-Character Base Commit SHA
                  </div>
                  <div className="text-sm font-mono text-[#A855F7] truncate">{repo.base_commit}</div>
                </div>
                <button
                  onClick={copySha}
                  className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200 flex items-center gap-1.5 shrink-0"
                >
                  <Copy className="w-3.5 h-3.5" />
                  Copy
                </button>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                  <div className="text-[10px] uppercase text-slate-400">Language</div>
                  <div className="text-sm font-mono font-bold text-white mt-0.5">{repo.language}</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                  <div className="text-[10px] uppercase text-slate-400">Native Runner</div>
                  <div className="text-sm font-mono font-bold text-[#00D4FF] mt-0.5">{repo.test_framework}</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                  <div className="text-[10px] uppercase text-slate-400">Active Branch</div>
                  <div className="text-sm font-mono font-bold text-white mt-0.5">{repo.branch || 'detached'}</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                  <div className="text-[10px] uppercase text-slate-400">Files Indexed</div>
                  <div className="text-sm font-mono font-bold text-white mt-0.5">{repo.file_count}</div>
                </div>
              </div>

              {/* Branch & Commit Selection */}
              {repo.available_commits.length > 0 && (
                <div className="flex flex-col sm:flex-row gap-2.5 pt-2 border-t border-slate-800">
                  <div className="flex-1">
                    <label className="text-[11px] uppercase tracking-wider text-slate-400 flex items-center gap-1">
                      <GitCommit className="w-3.5 h-3.5" /> Switch Branch / Commit
                    </label>
                    <select
                      value={selectedRef}
                      onChange={(e) => setSelectedRef(e.target.value)}
                      className="mt-1 w-full px-3 py-2 rounded-xl bg-[#040919] border border-slate-700 text-xs font-mono text-slate-200"
                    >
                      <option value="">-- Select branch or commit --</option>
                      {repo.available_branches.map((b) => (
                        <option key={`br-${b}`} value={b}>
                          branch: {b}
                        </option>
                      ))}
                      {repo.available_commits.map((c) => (
                        <option key={c.sha} value={c.sha}>
                          {c.short_sha} · {c.message}
                        </option>
                      ))}
                    </select>
                  </div>
                  <button
                    onClick={() => selectedRef && onCheckout(selectedRef)}
                    disabled={busy || !selectedRef}
                    className="self-end px-4 py-2 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-[#00D4FF] border border-[#00D4FF]/30 disabled:opacity-40"
                  >
                    Checkout Commit
                  </button>
                </div>
              )}
            </GlassCard>

            {/* Dependency Inspection */}
            <GlassCard>
              <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold mb-2">
                Dependency Inspection ({repo.dependencies.length})
              </div>
              <div className="max-h-72 overflow-y-auto space-y-2 pr-1">
                {repo.dependencies.length === 0 ? (
                  <div className="text-xs text-slate-500 italic">Zero external runtime dependencies declared (pure stdlib).</div>
                ) : (
                  repo.dependencies.map((d, i) => (
                    <div
                      key={`${d.name}-${i}`}
                      className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between gap-2"
                    >
                      <div>
                        <div className="text-xs font-mono font-semibold text-white">{d.name}</div>
                        <div className="text-[11px] text-slate-400">{d.source_file}</div>
                      </div>
                      <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#00D4FF]/10 text-[#00D4FF] border border-[#00D4FF]/25">
                        {d.spec || d.kind}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </GlassCard>
          </div>

          {/* Baseline Validation Gate */}
          <GlassCard glow={repo.baseline.status === 'passed' ? 'green' : repo.baseline.status === 'failed' ? 'red' : 'none'}>
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <div>
                <div className="text-[11px] uppercase tracking-[0.16em] text-[#00FF88] font-semibold">
                  Baseline Validation Gate
                </div>
                <h3 className="text-lg font-bold text-white">Native Test Suite Execution at Exact Base Commit</h3>
              </div>
              <div className="flex items-center gap-3">
                <StatusBadge status={repo.baseline.status} />
                <button
                  onClick={onRunBaseline}
                  disabled={busy}
                  className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00FF88] text-slate-950 hover:bg-[#00FF88]/90 disabled:opacity-40 flex items-center gap-2"
                >
                  <Play className="w-4 h-4 fill-current" />
                  Run Baseline Suite
                </button>
              </div>
            </div>

            {repo.baseline.executed_at ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                  <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                    <div className="text-[10px] uppercase text-slate-400">Command</div>
                    <div className="text-xs font-mono text-white mt-0.5 truncate">{repo.baseline.command}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                    <div className="text-[10px] uppercase text-slate-400">Passed</div>
                    <div className="text-lg font-mono font-bold text-[#00FF88]">{repo.baseline.passed_count}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                    <div className="text-[10px] uppercase text-slate-400">Failed</div>
                    <div className="text-lg font-mono font-bold text-[#FF3B6E]">{repo.baseline.failed_count}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                    <div className="text-[10px] uppercase text-slate-400">Exit Code</div>
                    <div className="text-lg font-mono font-bold text-white">{repo.baseline.exit_code}</div>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                    <div className="text-[10px] uppercase text-slate-400">Duration</div>
                    <div className="text-lg font-mono font-bold text-[#00D4FF]">{repo.baseline.duration_seconds}s</div>
                  </div>
                </div>
                <pre className="p-3.5 rounded-xl bg-[#030713] border border-slate-800 text-xs font-mono text-slate-300 max-h-64 overflow-y-auto whitespace-pre-wrap">
                  {repo.baseline.stdout || repo.baseline.stderr || repo.baseline.error_message}
                </pre>
              </div>
            ) : (
              <div className="p-6 rounded-xl bg-slate-900/50 border border-dashed border-slate-700 text-center text-sm text-slate-400 flex items-center justify-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-slate-500" />
                Run the baseline suite to prove all existing tests pass before feature discovery begins.
              </div>
            )}
          </GlassCard>
        </>
      )}
    </div>
  );
};
