import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Compass,
  Play,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import { FeatureCandidate, NoveltyStatus } from '../types';
import { PlotlyChart } from '../components/PlotlyChart';
import { GlassCard, SectionHeader, StatusBadge } from '../components/SharedUI';

export const NeedFinderView: React.FC<{
  candidates: FeatureCandidate[];
  weights: Record<string, number>;
  hasRepoDNA: boolean;
  busy: boolean;
  useLlm: boolean;
  onRunNeedFinder: () => void;
  onRescore: (weights: Record<string, number>) => void;
}> = ({ candidates, weights, hasRepoDNA, busy, useLlm, onRunNeedFinder, onRescore }) => {
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [minScore, setMinScore] = useState(0);
  const [selectedId, setSelectedId] = useState<string>('');
  const [localWeights, setLocalWeights] = useState<Record<string, number>>(weights);

  const filtered = candidates.filter((c) => {
    if (categoryFilter !== 'all' && c.category !== categoryFilter) return false;
    if (c.scores.composite_score < minScore) return false;
    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        c.name.toLowerCase().includes(q) ||
        c.use_case.toLowerCase().includes(q) ||
        c.components.some((x) => x.toLowerCase().includes(q))
      );
    }
    return true;
  });

  const activeCand =
    filtered.find((c) => c.candidate_id === selectedId) || filtered[0] || candidates[0];

  const radarData = useMemo(() => {
    const compareList = activeCand ? [activeCand] : [];
    const topOther = candidates.find((c) => activeCand && c.candidate_id !== activeCand.candidate_id);
    if (topOther) compareList.push(topOther);

    const axes = ['Usefulness', 'Novelty', 'Feasibility', 'Testability', 'Regression Safety'];
    const colors = ['#00D4FF', '#A855F7'];

    return compareList.map((c, idx) => ({
      type: 'scatterpolar',
      r: [
        c.scores.usefulness,
        c.scores.novelty,
        c.scores.feasibility,
        c.scores.testability,
        c.scores.regression_safety,
        c.scores.usefulness,
      ],
      theta: [...axes, axes[0]],
      fill: 'toself',
      name: `${c.candidate_id}: ${c.name.slice(0, 26)}`,
      line: { color: colors[idx % 2], width: 2 },
      fillcolor: idx === 0 ? 'rgba(0, 212, 255, 0.18)' : 'rgba(168, 85, 247, 0.14)',
    }));
  }, [activeCand, candidates]);

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<Compass className="w-6 h-6" />}
        eyebrow="Module 02 · Repository-Grounded Feature Discovery"
        title="NeedFinder Workspace"
        description="Propose practical feature opportunities grounded in RepoDNA extension points and score them via S = 0.25U + 0.25N + 0.20F + 0.15T + 0.15R."
        actions={
          <button
            onClick={onRunNeedFinder}
            disabled={busy || !hasRepoDNA}
            className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90 disabled:opacity-40 flex items-center gap-2"
          >
            <Play className="w-4 h-4 fill-current" />
            {useLlm ? 'Discover Features (AI + Validators)' : 'Discover Features (Deterministic)'}
          </button>
        }
      />

      {candidates.length === 0 ? (
        <GlassCard className="text-center py-12">
          <Sparkles className="w-10 h-10 text-[#00D4FF] mx-auto mb-3" />
          <div className="text-base font-semibold text-white">No feature candidates discovered yet</div>
          <p className="text-xs text-slate-400 mt-1">Run RepoDNA first, then click Discover Features.</p>
        </GlassCard>
      ) : (
        <>
          {/* Filter + Weight Calibration Row */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            <GlassCard className="xl:col-span-2">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#00D4FF] mb-3">
                <SlidersHorizontal className="w-4 h-4" />
                Candidate Filters & Weight Calibration
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
                <div className="relative">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search candidate or file..."
                    className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#040919] border border-slate-700 text-xs text-slate-200"
                  />
                </div>
                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="px-3 py-2 rounded-xl bg-[#040919] border border-slate-700 text-xs text-slate-200"
                >
                  <option value="all">All Behavioral Dimensions</option>
                  <option value="configuration">configuration</option>
                  <option value="state_lifecycle">state_lifecycle</option>
                  <option value="composition_interaction">composition_interaction</option>
                  <option value="data_transformation">data_transformation</option>
                  <option value="policy_control">policy_control</option>
                </select>
                <div>
                  <div className="flex justify-between text-[11px] font-mono text-slate-400">
                    <span>Min Composite Score</span>
                    <span className="text-[#00D4FF]">{minScore.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="0.95"
                    step="0.05"
                    value={minScore}
                    onChange={(e) => setMinScore(parseFloat(e.target.value))}
                    className="w-full accent-[#00D4FF] mt-1"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-3 border-t border-slate-800">
                {(['usefulness', 'novelty', 'feasibility', 'testability', 'regression_safety'] as const).map((k) => (
                  <div key={k}>
                    <div className="flex justify-between text-[10px] font-mono text-slate-400 uppercase">
                      <span>{k.replace('_', ' ')}</span>
                      <span className="text-[#A855F7]">{(localWeights[k] ?? 0.2).toFixed(2)}</span>
                    </div>
                    <input
                      type="range"
                      min="0.05"
                      max="0.5"
                      step="0.05"
                      value={localWeights[k] ?? 0.2}
                      onChange={(e) => setLocalWeights({ ...localWeights, [k]: parseFloat(e.target.value) })}
                      className="w-full accent-[#A855F7]"
                    />
                  </div>
                ))}
              </div>
              <div className="flex justify-end mt-3">
                <button
                  onClick={() => onRescore(localWeights)}
                  disabled={busy}
                  className="px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-[#A855F7]/20 text-[#d8b4fe] border border-[#A855F7]/40 hover:bg-[#A855F7]/30"
                >
                  Apply Weights & Re-Rank
                </button>
              </div>
            </GlassCard>

            {/* Feature-Quality Radar Chart */}
            <GlassCard>
              <div className="text-[11px] uppercase tracking-[0.16em] text-[#A855F7] font-semibold">
                Feature-Quality Radar
              </div>
              <PlotlyChart
                height={250}
                data={radarData}
                layout={{
                  margin: { l: 40, r: 40, t: 28, b: 28 },
                  polar: {
                    bgcolor: 'rgba(8, 16, 40, 0.4)',
                    radialaxis: { visible: true, range: [0, 1], gridcolor: 'rgba(0,212,255,0.15)' },
                    angularaxis: { gridcolor: 'rgba(0,212,255,0.15)' },
                  },
                  legend: { orientation: 'h', y: -0.18, font: { size: 10 } },
                }}
              />
            </GlassCard>
          </div>

          {/* Candidate Cards */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {filtered.map((c) => {
              const isSelected = activeCand?.candidate_id === c.candidate_id;
              return (
                <GlassCard
                  key={c.candidate_id}
                  glow={c.selected_for_task ? 'green' : isSelected ? 'cyan' : 'none'}
                  className="cursor-pointer"
                >
                  <div onClick={() => setSelectedId(c.candidate_id)}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded-lg bg-[#00D4FF]/15 text-[#00D4FF] font-mono text-xs font-bold">
                          {c.candidate_id}
                        </span>
                        <span className="px-2 py-0.5 rounded-lg bg-[#A855F7]/15 text-[#d8b4fe] font-mono text-[11px]">
                          {c.category}
                        </span>
                        {c.selected_for_task && (
                          <span className="px-2 py-0.5 rounded-lg bg-[#00FF88]/15 text-[#00FF88] font-mono text-[11px]">
                            SELECTED TASK
                          </span>
                        )}
                      </div>
                      <StatusBadge status={c.novelty_status} />
                    </div>

                    <h3 className="text-base font-bold text-white mt-2.5">{c.name}</h3>
                    <p className="text-xs text-slate-300 mt-1">{c.use_case}</p>

                    <div className="mt-3 p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 text-[11px] font-mono text-slate-300">
                      <div>
                        <span className="text-slate-500">References:</span> {c.source_references.join(', ') || 'N/A'}
                      </div>
                      <div className="mt-0.5">
                        <span className="text-slate-500">Components:</span> {c.components.join(', ')}
                      </div>
                    </div>

                    <div className="grid grid-cols-6 gap-2 mt-3 text-center">
                      {[
                        ['Score', c.scores.composite_score.toFixed(2), 'text-[#00D4FF]'],
                        ['Useful', c.scores.usefulness.toFixed(2), 'text-slate-200'],
                        ['Novel', c.scores.novelty.toFixed(2), 'text-[#00FF88]'],
                        ['Feas.', c.scores.feasibility.toFixed(2), 'text-slate-200'],
                        ['Test', c.scores.testability.toFixed(2), 'text-slate-200'],
                        ['Safe', c.scores.regression_safety.toFixed(2), 'text-slate-200'],
                      ].map(([lbl, val, clr]) => (
                        <div key={lbl} className="p-1.5 rounded-lg bg-[#040919] border border-slate-800">
                          <div className="text-[9px] uppercase text-slate-500">{lbl}</div>
                          <div className={`text-xs font-mono font-bold ${clr}`}>{val}</div>
                        </div>
                      ))}
                    </div>

                    <details className="mt-3 text-xs text-slate-300">
                      <summary className="cursor-pointer text-[#00D4FF] font-medium">
                        Acceptance Criteria ({c.acceptance_criteria.length}) & Regression Surface
                      </summary>
                      <ul className="list-disc pl-5 mt-2 space-y-1 text-slate-300">
                        {c.acceptance_criteria.map((ac, idx) => (
                          <li key={idx}>{ac}</li>
                        ))}
                      </ul>
                      <div className="mt-2 text-[11px] font-mono text-slate-400">
                        Regression surface: {c.regression_surface.join(', ')}
                      </div>
                    </details>
                  </div>
                </GlassCard>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
};

export const NoveltyValidatorView: React.FC<{
  candidates: FeatureCandidate[];
  hasRepo: boolean;
  busy: boolean;
  onRunNovelty: () => void;
  onOverrideNovelty: (candidateId: string, status: NoveltyStatus, reason: string) => void;
}> = ({ candidates, hasRepo, busy, onRunNovelty, onOverrideNovelty }) => {
  const [selectedCandId, setSelectedCandId] = useState<string>('');
  const [overrideReason, setOverrideReason] = useState('Verified absent after manual source & test inspection');

  const active = candidates.find((c) => c.candidate_id === selectedCandId) || candidates[0];
  const ev = active?.novelty_evidence;

  const evidenceBuckets = ev
    ? [
        { label: 'Source Code Matches', items: ev.source_code_matches },
        { label: 'Public API Matches', items: ev.api_matches },
        { label: 'Documentation Matches', items: ev.doc_matches },
        { label: 'Test Suite Matches', items: ev.test_matches },
        { label: 'Git History Matches', items: ev.git_history_matches },
      ]
    : [];

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<ShieldAlert className="w-6 h-6" />}
        eyebrow="Repository-Relative Novelty Gate"
        title="Novelty Validator"
        description="Verify that proposed features do not already exist in source code, public APIs, documentation, existing tests, or Git commit history."
        actions={
          <button
            onClick={onRunNovelty}
            disabled={busy || !hasRepo || candidates.length === 0}
            className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90 disabled:opacity-40 flex items-center gap-2"
          >
            <Play className="w-4 h-4 fill-current" />
            Re-Run 5-Source Novelty Check
          </button>
        }
      />

      {candidates.length === 0 ? (
        <GlassCard className="text-center py-12 text-slate-400">
          Discover feature candidates in NeedFinder first to run novelty verification.
        </GlassCard>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
          {/* Candidate Selector List */}
          <GlassCard className="space-y-2.5 max-h-[640px] overflow-y-auto">
            <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold mb-2">
              Candidates ({candidates.length})
            </div>
            {candidates.map((c) => (
              <button
                key={c.candidate_id}
                onClick={() => setSelectedCandId(c.candidate_id)}
                className={`w-full text-left p-3 rounded-xl border transition ${
                  active?.candidate_id === c.candidate_id
                    ? 'bg-[#00D4FF]/12 border-[#00D4FF]/50'
                    : 'bg-slate-900/60 border-slate-800 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-[#00D4FF]">{c.candidate_id}</span>
                  <StatusBadge status={c.novelty_status} />
                </div>
                <div className="text-xs font-semibold text-white mt-1 line-clamp-2">{c.name}</div>
                <div className="text-[11px] font-mono text-slate-400 mt-1">
                  Max overlap: {((c.novelty_evidence?.max_similarity ?? 0) * 100).toFixed(0)}%
                </div>
              </button>
            ))}
          </GlassCard>

          {/* Evidence Drill-down Panel */}
          <GlassCard className="xl:col-span-2">
            {active && ev ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                  <div>
                    <div className="text-xs font-mono text-[#A855F7]">{active.candidate_id}</div>
                    <h3 className="text-lg font-bold text-white">{active.name}</h3>
                  </div>
                  <StatusBadge status={active.novelty_status} />
                </div>

                {ev.warnings.length > 0 && (
                  <div className="p-3 rounded-xl bg-[#FFA500]/10 border border-[#FFA500]/40 text-xs text-amber-200 flex items-start gap-2">
                    <AlertTriangle className="w-4 h-4 text-[#FFA500] shrink-0 mt-0.5" />
                    <div>{ev.warnings.join(' ')}</div>
                  </div>
                )}

                <p className="text-xs text-slate-300 bg-slate-900/70 p-3 rounded-xl border border-slate-800">
                  {ev.rationale}
                </p>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {evidenceBuckets.map((b) => (
                    <div key={b.label} className="p-3 rounded-xl bg-[#040919] border border-slate-800">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-xs font-semibold text-white">{b.label}</span>
                        <span className="text-xs font-mono text-[#00D4FF]">{b.items.length} hits</span>
                      </div>
                      {b.items.length === 0 ? (
                        <div className="text-[11px] text-[#00FF88] font-mono">0 conflicting matches found.</div>
                      ) : (
                        <div className="space-y-1.5 max-h-36 overflow-y-auto">
                          {b.items.map((m, idx) => (
                            <div key={idx} className="p-2 rounded-lg bg-slate-900/80 text-[11px] font-mono">
                              <div className="flex justify-between text-[#A855F7]">
                                <span>{m.file_or_commit} {m.line_or_ref}</span>
                                <span>{(m.similarity * 100).toFixed(0)}%</span>
                              </div>
                              <div className="text-slate-300 truncate mt-0.5">{m.snippet}</div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>

                {/* Reviewer Override Control */}
                <div className="pt-3 border-t border-slate-800">
                  <div className="text-[11px] uppercase tracking-wider text-slate-400 mb-2">
                    Manual Reviewer Audit Override (Recorded in Evidence Report)
                  </div>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input
                      type="text"
                      value={overrideReason}
                      onChange={(e) => setOverrideReason(e.target.value)}
                      className="flex-1 px-3 py-2 rounded-xl bg-[#040919] border border-slate-700 text-xs text-slate-200"
                      placeholder="Audit reason..."
                    />
                    <div className="flex gap-2">
                      {(['verified', 'uncertain', 'duplicate'] as NoveltyStatus[]).map((st) => (
                        <button
                          key={st}
                          onClick={() => onOverrideNovelty(active.candidate_id, st, overrideReason)}
                          className="px-3 py-2 rounded-xl text-xs font-mono font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
                        >
                          Mark {st}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="text-sm text-slate-400">Select a candidate to inspect novelty evidence.</div>
            )}
          </GlassCard>
        </div>
      )}
    </div>
  );
};
