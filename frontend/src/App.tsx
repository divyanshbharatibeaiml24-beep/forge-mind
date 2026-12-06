import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Bell,
  ChevronLeft,
  ChevronRight,
  Compass,
  Cpu,
  FileCheck2,
  FlaskConical,
  GitBranch,
  Layers,
  Loader2,
  Package,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Zap,
} from 'lucide-react';
import { api } from './api';
import { KPIs, NavKey, NoveltyStatus, PipelineState, SystemHealth } from './types';
import { ToastItem, ToastStack } from './components/SharedUI';
import { OverviewView } from './views/OverviewView';
import { RepoManagerView } from './views/RepoManagerView';
import { RepoDNAView } from './views/RepoDNAView';
import { NeedFinderView, NoveltyValidatorView } from './views/NeedFinderAndNoveltyViews';
import { BehaviorSpaceView } from './views/BehaviorSpaceView';
import { ProofEngineView } from './views/ProofEngineView';
import { TrustGateView } from './views/TrustGateView';
import { EvidenceReportsView, SettingsView, TaskPackagesView } from './views/PackagesAndReportsViews';

const NAV_ITEMS: Array<{ key: NavKey; label: string; short: string; icon: React.ReactNode }> = [
  { key: 'overview', label: 'Overview', short: 'Overview', icon: <Activity className="w-4 h-4" /> },
  { key: 'repo', label: 'Repository Manager', short: 'Repo', icon: <GitBranch className="w-4 h-4" /> },
  { key: 'repodna', label: 'RepoDNA', short: 'RepoDNA', icon: <Cpu className="w-4 h-4" /> },
  { key: 'needfinder', label: 'NeedFinder', short: 'NeedFinder', icon: <Compass className="w-4 h-4" /> },
  { key: 'novelty', label: 'Novelty Validator', short: 'Novelty', icon: <ShieldAlert className="w-4 h-4" /> },
  { key: 'behaviorspace', label: 'BehaviorSpace', short: 'BehaviorSpace', icon: <Layers className="w-4 h-4" /> },
  { key: 'proofengine', label: 'ProofEngine', short: 'ProofEngine', icon: <FlaskConical className="w-4 h-4" /> },
  { key: 'trustgate', label: 'TrustGate', short: 'TrustGate', icon: <ShieldCheck className="w-4 h-4" /> },
  { key: 'packages', label: 'Task Packages', short: 'Packages', icon: <Package className="w-4 h-4" /> },
  { key: 'evidence', label: 'Evidence & Reports', short: 'Evidence', icon: <FileCheck2 className="w-4 h-4" /> },
  { key: 'settings', label: 'Settings', short: 'Settings', icon: <Settings className="w-4 h-4" /> },
];

const DEFAULT_KPIS: KPIs = {
  repository_status: 'NOT LOADED',
  analysis_progress_pct: 0,
  completed_stages: 0,
  total_stages: 8,
  discovered_candidates: 0,
  generated_tasks: 0,
  target_tasks: 5,
  proof_passed: 0,
  nop_passed: 0,
  oracle_passed: 0,
  avg_mutation_score: null,
  release_ready: false,
};

export default function App() {
  const [nav, setNav] = useState<NavKey>('overview');
  const [collapsed, setCollapsed] = useState(false);
  const [state, setState] = useState<PipelineState | null>(null);
  const [kpis, setKpis] = useState<KPIs>(DEFAULT_KPIS);
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [busy, setBusy] = useState(false);
  const [busyLabel, setBusyLabel] = useState('');
  const [useLlm, setUseLlm] = useState(true);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);

  const pushToast = useCallback((type: ToastItem['type'], title: string, message?: string) => {
    const id = `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev.slice(-4), { id, type, title, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 5000);
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [stRes, hRes] = await Promise.all([api.getState(), api.getHealth()]);
      setState(stRes.state);
      setKpis(stRes.kpis);
      setHealth(hRes);
    } catch (e: any) {
      // silent during initial boot
    }
  }, []);

  useEffect(() => {
    refreshAll();
    const es = new EventSource('/api/events/stream');
    es.onmessage = (msg) => {
      try {
        const evt = JSON.parse(msg.data);
        setState((prev) => {
          if (!prev) return prev;
          if (prev.events.some((e) => e.id === evt.id)) return prev;
          return { ...prev, events: [...prev.events.slice(-400), evt] };
        });
        // Refresh full state when stage milestones finish
        if (evt.level === 'success' || evt.level === 'error' || evt.stage === 'PIPELINE') {
          refreshAll();
        }
      } catch {
        // ignore keepalive
      }
    };
    return () => es.close();
  }, [refreshAll]);

  const runAction = async (label: string, fn: () => Promise<any>, successTitle: string) => {
    setBusy(true);
    setBusyLabel(label);
    try {
      await fn();
      await refreshAll();
      pushToast('success', successTitle);
    } catch (e: any) {
      pushToast('error', `${label} Failed`, e.message);
    } finally {
      setBusy(false);
      setBusyLabel('');
    }
  };

  const healthDot = (ok?: boolean, warn?: boolean) =>
    ok ? 'bg-[#00FF88] shadow-[0_0_8px_#00FF88]' : warn ? 'bg-[#FFA500] shadow-[0_0_8px_#FFA500]' : 'bg-[#FF3B6E]';

  const recentAlerts = (state?.events || []).slice(-6).reverse();

  return (
    <div className="min-h-screen flex cyber-grid-bg text-slate-100">
      {/* Persistent Collapsible Left Sidebar */}
      <aside
        className={`sticky top-0 h-screen shrink-0 flex flex-col border-r border-[#00D4FF]/15 bg-[#040919]/90 backdrop-blur-xl transition-all duration-200 z-30 ${
          collapsed ? 'w-[74px]' : 'w-64'
        }`}
      >
        {/* Brand */}
        <div className="h-16 px-4 flex items-center justify-between border-b border-[#00D4FF]/15">
          {!collapsed && (
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-[#00D4FF] to-[#A855F7] flex items-center justify-center shadow-[0_0_16px_rgba(0,212,255,0.45)]">
                <Zap className="w-4 h-4 text-slate-950 fill-current" />
              </div>
              <div>
                <div className="text-sm font-extrabold tracking-wider text-white">FORGE-MIND</div>
                <div className="text-[10px] font-mono text-[#00D4FF]">TASK FACTORY v1.0</div>
              </div>
            </div>
          )}
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-[#00D4FF]/50 text-slate-300"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 overflow-y-auto p-2.5 space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = nav === item.key;
            return (
              <button
                key={item.key}
                onClick={() => setNav(item.key)}
                title={item.label}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-medium transition ${
                  active
                    ? 'bg-[#00D4FF]/15 text-[#00D4FF] border border-[#00D4FF]/40 shadow-[0_0_18px_-6px_rgba(0,212,255,0.5)]'
                    : 'text-slate-300 hover:bg-slate-900/80 hover:text-white border border-transparent'
                }`}
              >
                <span className="shrink-0">{item.icon}</span>
                {!collapsed && <span className="truncate">{item.label}</span>}
              </button>
            );
          })}
        </nav>

        {/* Health Indicators */}
        <div className="p-3 border-t border-[#00D4FF]/15 space-y-2 bg-[#030713]/70">
          {!collapsed && (
            <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-slate-500">
              System Health
            </div>
          )}
          {[
            {
              label: 'Repository',
              ok: health?.repository_connected,
              warn: false,
              detail: health?.repository_label || 'Disconnected',
            },
            {
              label: 'NVIDIA API',
              ok: health?.nvidia_api_verified,
              warn: health?.nvidia_api_configured && !health?.nvidia_api_verified,
              detail: health?.nvidia_status_detail || 'Not configured',
            },
            {
              label: 'Docker',
              ok: health?.docker_available,
              warn: false,
              detail: health?.docker_detail || 'Unavailable',
            },
            {
              label: 'Harbor',
              ok: health?.harbor_available,
              warn: false,
              detail: health?.harbor_detail || 'Not installed',
            },
          ].map((h) => (
            <div key={h.label} title={h.detail} className="flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 min-w-0">
                <span className={`w-2 h-2 rounded-full shrink-0 ${healthDot(h.ok, h.warn)}`} />
                {!collapsed && <span className="text-slate-300 truncate">{h.label}</span>}
              </div>
              {!collapsed && (
                <span className="text-[10px] font-mono text-slate-400 truncate max-w-[110px]">
                  {h.ok ? 'ONLINE' : h.warn ? 'CONFIGURED' : 'OFFLINE'}
                </span>
              )}
            </div>
          ))}
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Toolbar */}
        <header className="sticky top-0 z-20 h-16 px-5 border-b border-[#00D4FF]/15 bg-[#040919]/85 backdrop-blur-xl flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            {/* Active Repository Pill */}
            <button
              onClick={() => setNav('repo')}
              className="px-3 py-1.5 rounded-xl bg-slate-900/90 border border-slate-700/80 hover:border-[#00D4FF]/50 text-xs font-mono flex items-center gap-2 truncate max-w-[260px]"
            >
              <GitBranch className="w-3.5 h-3.5 text-[#00D4FF] shrink-0" />
              <span className="truncate">
                {state?.repository
                  ? `${state.repository.repository_name} @ ${state.repository.base_commit.slice(0, 8)}`
                  : 'Select Repository'}
              </span>
            </button>

            {/* Module Dropdown */}
            <select
              value={nav}
              onChange={(e) => setNav(e.target.value as NavKey)}
              className="px-3 py-1.5 rounded-xl bg-slate-900/90 border border-slate-700/80 text-xs font-medium text-slate-200 hidden sm:block"
            >
              {NAV_ITEMS.map((item) => (
                <option key={item.key} value={item.key}>
                  Module: {item.label}
                </option>
              ))}
            </select>

            {/* Quick-access Pill Navigation */}
            <div className="hidden 2xl:flex items-center gap-1.5 ml-2">
              {(['overview', 'repo', 'repodna', 'needfinder', 'behaviorspace', 'proofengine', 'trustgate'] as NavKey[]).map(
                (k) => {
                  const item = NAV_ITEMS.find((n) => n.key === k)!;
                  return (
                    <button
                      key={k}
                      onClick={() => setNav(k)}
                      className={`px-2.5 py-1 rounded-full text-[11px] font-medium transition ${
                        nav === k
                          ? 'bg-[#00D4FF] text-slate-950 font-semibold'
                          : 'bg-slate-900/70 text-slate-400 hover:text-white border border-slate-800'
                      }`}
                    >
                      {item.short}
                    </button>
                  );
                }
              )}
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            {/* Execution Status */}
            <div className="px-3 py-1.5 rounded-xl bg-slate-900/90 border border-slate-800 text-xs font-mono flex items-center gap-2">
              {busy ? (
                <>
                  <Loader2 className="w-3.5 h-3.5 text-[#00D4FF] animate-spin" />
                  <span className="text-[#00D4FF]">{busyLabel || 'Executing...'}</span>
                </>
              ) : (
                <>
                  <span className={`w-2 h-2 rounded-full ${kpis.release_ready ? 'bg-[#00FF88]' : 'bg-[#00D4FF]'}`} />
                  <span className="text-slate-300">{kpis.release_ready ? 'READY' : 'STANDBY'}</span>
                </>
              )}
            </div>

            {/* Notifications */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen(!notifOpen)}
                className="p-2 rounded-xl bg-slate-900/90 border border-slate-800 hover:border-[#00D4FF]/40 text-slate-300 relative"
              >
                <Bell className="w-4 h-4" />
                {recentAlerts.length > 0 && (
                  <span className="absolute -top-1 -right-1 px-1.5 py-0.2 rounded-full bg-[#00D4FF] text-slate-950 text-[10px] font-bold">
                    {recentAlerts.length}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 glass-card rounded-2xl p-3 z-50 border border-[#00D4FF]/30">
                  <div className="text-[11px] font-mono uppercase tracking-wider text-[#00D4FF] mb-2">
                    Recent Pipeline Events
                  </div>
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {recentAlerts.length === 0 ? (
                      <div className="text-xs text-slate-500">No events recorded yet.</div>
                    ) : (
                      recentAlerts.map((ev) => (
                        <div key={ev.id} className="p-2 rounded-lg bg-slate-900/80 text-xs">
                          <div className="font-mono text-[10px] text-[#A855F7]">{ev.stage}</div>
                          <div className="text-slate-200 mt-0.5">{ev.message}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Main Workspace Container */}
        <main className="flex-1 p-5 lg:p-7 max-w-[1680px] w-full mx-auto space-y-6">
          {/* Glowing FORGE-MIND Header Banner */}
          <div className="relative overflow-hidden rounded-2xl p-5 lg:p-6 border border-[#00D4FF]/30 bg-gradient-to-r from-[#071430]/95 via-[#0B173D]/90 to-[#140E35]/95 shadow-[0_0_40px_-15px_rgba(0,212,255,0.4)]">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 relative z-10">
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-mono uppercase tracking-[0.18em] bg-[#00D4FF]/15 text-[#00D4FF] border border-[#00D4FF]/40">
                    Track 1 · Autonomous Coding Task Factory
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-mono uppercase tracking-[0.18em] bg-[#A855F7]/15 text-[#d8b4fe] border border-[#A855F7]/40">
                    Harbor 0.25.x
                  </span>
                </div>
                <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white mt-2">
                  FORGE-MIND{' '}
                  <span className="bg-gradient-to-r from-[#00D4FF] via-[#A855F7] to-[#00FF88] bg-clip-text text-transparent">
                    AI Software Engineering Command Center
                  </span>
                </h1>
                <p className="text-sm text-slate-300 mt-1 font-medium">
                  Discover the feature. Engineer the challenge. Prove the solution.
                </p>
              </div>
              {state?.repository && (
                <div className="px-4 py-2.5 rounded-xl bg-[#040919]/80 border border-[#A855F7]/35 font-mono text-xs">
                  <div className="text-[10px] uppercase text-slate-400">Active Commit Anchor</div>
                  <div className="text-[#A855F7] font-semibold mt-0.5">
                    {state.repository.repository_name} · {state.repository.base_commit.slice(0, 12)}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Persistent Full-Width KPI Ribbon */}
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3.5">
            <div className="glass-card rounded-2xl p-4">
              <div className="text-[10px] uppercase tracking-[0.14em] text-slate-400 font-semibold">
                Repository Status
              </div>
              <div className="text-base sm:text-lg font-mono font-bold text-[#00D4FF] mt-1.5 truncate">
                {kpis.repository_status}
              </div>
              <div className="text-[11px] text-slate-400 truncate mt-0.5">
                {kpis.repository_name || 'No repo attached'}
              </div>
            </div>

            <div className="glass-card rounded-2xl p-4">
              <div className="text-[10px] uppercase tracking-[0.14em] text-slate-400 font-semibold">
                Analysis Progress
              </div>
              <div className="text-xl sm:text-2xl font-mono font-bold text-white mt-1">
                {kpis.analysis_progress_pct}%
              </div>
              <div className="w-full h-1.5 bg-slate-800 rounded-full mt-2 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-[#00D4FF] to-[#00FF88] transition-all duration-300"
                  style={{ width: `${kpis.analysis_progress_pct}%` }}
                />
              </div>
            </div>

            <div className="glass-card rounded-2xl p-4">
              <div className="text-[10px] uppercase tracking-[0.14em] text-slate-400 font-semibold">
                Feature Candidates
              </div>
              <div className="text-xl sm:text-2xl font-mono font-bold text-[#A855F7] mt-1">
                {kpis.discovered_candidates}
              </div>
              <div className="text-[11px] text-slate-400 mt-0.5">RepoDNA grounded</div>
            </div>

            <div className="glass-card rounded-2xl p-4">
              <div className="text-[10px] uppercase tracking-[0.14em] text-slate-400 font-semibold">
                Generated Tasks
              </div>
              <div className="text-xl sm:text-2xl font-mono font-bold text-white mt-1">
                {kpis.generated_tasks} <span className="text-sm text-slate-500">/ {kpis.target_tasks}</span>
              </div>
              <div className="text-[11px] text-slate-400 mt-0.5">5-dimension distinct</div>
            </div>

            <div className="glass-card rounded-2xl p-4">
              <div className="text-[10px] uppercase tracking-[0.14em] text-slate-400 font-semibold">
                NOP Validation (0.0)
              </div>
              <div
                className={`text-xl sm:text-2xl font-mono font-bold mt-1 ${
                  kpis.nop_passed === 5 ? 'text-[#00FF88]' : 'text-[#00D4FF]'
                }`}
              >
                {kpis.nop_passed} <span className="text-sm text-slate-500">/ 5</span>
              </div>
              <div className="text-[11px] text-slate-400 mt-0.5">Feature fail + reg pass</div>
            </div>

            <div className="glass-card rounded-2xl p-4">
              <div className="text-[10px] uppercase tracking-[0.14em] text-slate-400 font-semibold">
                ORACLE Validation (1.0)
              </div>
              <div
                className={`text-xl sm:text-2xl font-mono font-bold mt-1 ${
                  kpis.oracle_passed === 5 ? 'text-[#00FF88]' : 'text-[#FFA500]'
                }`}
              >
                {kpis.oracle_passed} <span className="text-sm text-slate-500">/ 5</span>
              </div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                {kpis.avg_mutation_score != null ? `Mut score ${kpis.avg_mutation_score}%` : 'Patch + tests pass'}
              </div>
            </div>
          </div>

          {/* Active Page View */}
          {nav === 'overview' && state && (
            <OverviewView
              state={state}
              kpis={kpis}
              busy={busy}
              useLlm={useLlm}
              setUseLlm={setUseLlm}
              onRunAll={() =>
                runAction(
                  'Starting Full Pipeline',
                  () => api.runFullPipeline(useLlm, true),
                  'Pipeline execution started in background'
                )
              }
              onLoadSample={() =>
                runAction('Loading Sample Repo', () => api.loadSampleRepo(), 'Sample Python CLI repo loaded')
              }
              onNavigate={setNav}
            />
          )}

          {nav === 'repo' && (
            <RepoManagerView
              repo={state?.repository}
              busy={busy}
              onClone={(url, ref) =>
                runAction('Cloning Repository', () => api.cloneRepo(url, ref), 'Repository cloned & verified')
              }
              onUploadZip={(file) =>
                runAction('Extracting ZIP Archive', () => api.uploadZip(file), 'ZIP archive ingested')
              }
              onLoadSample={() =>
                runAction('Loading Sample Repo', () => api.loadSampleRepo(), 'Sample Python CLI repo loaded')
              }
              onCheckout={(ref) =>
                runAction('Checking Out Commit', () => api.checkoutRef(ref), `Checked out ${ref}`)
              }
              onRunBaseline={() =>
                runAction('Running Baseline Tests', () => api.runBaseline(), 'Baseline suite completed')
              }
              onToast={pushToast}
            />
          )}

          {nav === 'repodna' && (
            <RepoDNAView
              repodna={state?.repodna}
              hasRepo={Boolean(state?.repository)}
              busy={busy}
              onRunRepoDNA={() =>
                runAction('Analyzing RepoDNA', () => api.runRepoDNA(), 'RepoDNA intelligence report ready')
              }
            />
          )}

          {nav === 'needfinder' && (
            <NeedFinderView
              candidates={state?.candidates || []}
              weights={state?.scoring_weights || {}}
              hasRepoDNA={Boolean(state?.repodna)}
              busy={busy}
              useLlm={useLlm}
              onRunNeedFinder={() =>
                runAction(
                  'Discovering Feature Candidates',
                  () => api.runNeedFinder(useLlm),
                  'Feature candidates discovered & scored'
                )
              }
              onRescore={(weights) =>
                runAction('Re-scoring Candidates', () => api.rescoreCandidates(weights), 'Candidates re-ranked')
              }
            />
          )}

          {nav === 'novelty' && (
            <NoveltyValidatorView
              candidates={state?.candidates || []}
              hasRepo={Boolean(state?.repository)}
              busy={busy}
              onRunNovelty={() =>
                runAction('Validating Novelty', () => api.runNovelty(), '5-source novelty check complete')
              }
              onOverrideNovelty={(cid, status, reason) =>
                runAction(
                  'Recording Override',
                  () => api.overrideNovelty(cid, status as NoveltyStatus, reason),
                  `${cid} marked ${status}`
                )
              }
            />
          )}

          {nav === 'behaviorspace' && (
            <BehaviorSpaceView
              behaviorspace={state?.behaviorspace}
              candidateCount={state?.candidates.length || 0}
              busy={busy}
              onRunBehaviorSpace={() =>
                runAction(
                  'Running BehaviorSpace',
                  () => api.runBehaviorSpace(),
                  '5 distinct tasks selected'
                )
              }
            />
          )}

          {nav === 'proofengine' && (
            <ProofEngineView
              tasks={state?.tasks || []}
              busy={busy}
              useLlm={useLlm}
              onRunAll={(runMut) =>
                runAction(
                  'Running ProofEngine (All 5)',
                  () => api.runProofEngineAll(useLlm, runMut),
                  'ProofEngine finished all 5 tasks'
                )
              }
              onRunOne={(tid, runMut) =>
                runAction(
                  `Building ${tid}`,
                  () => api.runProofEngineTask(tid, useLlm, runMut),
                  `${tid} ProofEngine completed`
                )
              }
              onUpdateProof={(tid, patch, testCode, runMut) =>
                runAction(
                  `Updating ${tid}`,
                  () => api.updateProofTask(tid, patch, testCode, runMut),
                  `${tid} patch & tests verified`
                )
              }
            />
          )}

          {nav === 'trustgate' && state && (
            <TrustGateView
              state={state}
              busy={busy}
              onRunAll={() =>
                runAction(
                  'Running TrustGate (All 5)',
                  () => api.runTrustGateAll(),
                  'TrustGate Harbor validation completed'
                )
              }
              onRunOne={(tid) =>
                runAction(
                  `Validating ${tid}`,
                  () => api.runTrustGateTask(tid),
                  `${tid} TrustGate validation completed`
                )
              }
            />
          )}

          {nav === 'packages' && <TaskPackagesView tasks={state?.tasks || []} />}

          {nav === 'evidence' && state && <EvidenceReportsView state={state} />}

          {nav === 'settings' && <SettingsView onRefresh={refreshAll} onToast={pushToast} />}
        </main>
      </div>

      <ToastStack
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}
