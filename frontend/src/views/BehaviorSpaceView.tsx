import React, { useMemo, useState } from 'react';
import { Layers, Network, Play } from 'lucide-react';
import { BehaviorSpaceReport } from '../types';
import { PlotlyChart } from '../components/PlotlyChart';
import { GlassCard, SectionHeader, StatusBadge } from '../components/SharedUI';

export const BehaviorSpaceView: React.FC<{
  behaviorspace?: BehaviorSpaceReport | null;
  candidateCount: number;
  busy: boolean;
  onRunBehaviorSpace: () => void;
}> = ({ behaviorspace, candidateCount, busy, onRunBehaviorSpace }) => {
  const [selectedPairIdx, setSelectedPairIdx] = useState(0);

  const heatmapData = useMemo(() => {
    if (!behaviorspace || !behaviorspace.selected_task_ids.length) return [];
    const labels = behaviorspace.selected_task_ids;
    return [
      {
        type: 'heatmap',
        z: behaviorspace.diversity_matrix,
        x: labels,
        y: labels,
        colorscale: [
          [0, '#FF3B6E'],
          [0.45, '#FFA500'],
          [0.75, '#00D4FF'],
          [1, '#00FF88'],
        ],
        zmin: 0,
        zmax: 1,
        text: behaviorspace.diversity_matrix.map((row) => row.map((v) => `${(v * 100).toFixed(0)}%`)),
        texttemplate: '%{text}',
        hovertemplate: '%{y} vs %{x}<br>Behavioral Diversity: %{z:.2f}<extra></extra>',
      },
    ];
  }, [behaviorspace]);

  // Similarity Graph across the 5 tasks
  const simGraphData = useMemo(() => {
    if (!behaviorspace || behaviorspace.fingerprints.length === 0) return [];
    const fps = behaviorspace.fingerprints;
    const pos: Record<string, { x: number; y: number }> = {};
    fps.forEach((fp, i) => {
      const ang = (2 * Math.PI * i) / fps.length;
      pos[fp.task_id] = { x: Math.cos(ang), y: Math.sin(ang) };
    });

    const traces: any[] = [];
    behaviorspace.pairwise_comparisons.forEach((p) => {
      const a = pos[p.task_a];
      const b = pos[p.task_b];
      if (!a || !b) return;
      traces.push({
        x: [a.x, b.x],
        y: [a.y, b.y],
        mode: 'lines',
        line: {
          width: Math.max(1, p.overall_similarity * 5),
          color: p.flagged_superficial ? '#FF3B6E' : 'rgba(0, 212, 255, 0.35)',
        },
        hoverinfo: 'text',
        hovertext: `${p.task_a} ↔ ${p.task_b}: similarity ${(p.overall_similarity * 100).toFixed(0)}%`,
        showlegend: false,
      });
    });

    traces.push({
      x: fps.map((f) => pos[f.task_id].x),
      y: fps.map((f) => pos[f.task_id].y),
      mode: 'markers+text',
      text: fps.map((f) => `${f.task_id}\n(${f.category})`),
      textposition: 'top center',
      textfont: { size: 10, color: '#e2e8f0', family: 'JetBrains Mono, monospace' },
      marker: { size: 20, color: '#A855F7', line: { color: '#00D4FF', width: 2 } },
      hovertext: fps.map((f) => `${f.task_id}: ${f.feature_title}`),
      hoverinfo: 'text',
      showlegend: false,
    });
    return traces;
  }, [behaviorspace]);

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<Layers className="w-6 h-6" />}
        eyebrow="Module 03 · Five-Dimension Behavioral Diversification"
        title="BehaviorSpace Workspace"
        description="Enforce substantive behavioral diversity across exactly five tasks (configuration, state lifecycle, composition, data transformation, policy control)."
        actions={
          <button
            onClick={onRunBehaviorSpace}
            disabled={busy || candidateCount < 5}
            className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90 disabled:opacity-40 flex items-center gap-2"
          >
            <Play className="w-4 h-4 fill-current" />
            Select 5 Distinct Tasks
          </button>
        }
      />

      {!behaviorspace ? (
        <GlassCard className="text-center py-12">
          <Network className="w-10 h-10 text-[#A855F7] mx-auto mb-3" />
          <div className="text-base font-semibold text-white">BehaviorSpace has not selected the 5 tasks yet</div>
          <p className="text-xs text-slate-400 mt-1">Run NeedFinder to populate at least 5 candidates, then select 5 distinct tasks.</p>
        </GlassCard>
      ) : (
        <>
          {/* Summary + Pairwise Diversity Matrix + Similarity Graph */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            <GlassCard>
              <div className="flex items-center justify-between mb-2">
                <div>
                  <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold">
                    5×5 Behavioral Diversity Matrix
                  </div>
                  <p className="text-xs text-slate-400">
                    Higher values (cyan/green) indicate genuine differences in rules, I/O contracts, and state semantics.
                  </p>
                </div>
                <StatusBadge
                  status={behaviorspace.all_distinct_passed ? 'passed' : 'warning'}
                  label={`MEAN DIV ${(behaviorspace.mean_diversity * 100).toFixed(0)}%`}
                />
              </div>
              <PlotlyChart
                height={320}
                data={heatmapData}
                layout={{ margin: { l: 70, r: 20, t: 20, b: 50 } }}
              />
            </GlassCard>

            <GlassCard>
              <div className="flex items-center justify-between mb-2">
                <div>
                  <div className="text-[11px] uppercase tracking-[0.16em] text-[#A855F7] font-semibold">
                    Pairwise Similarity Network Graph
                  </div>
                  <p className="text-xs text-slate-400">
                    Distinguishes structural behavioral separation from superficial wording overlap.
                  </p>
                </div>
              </div>
              <PlotlyChart
                height={320}
                data={simGraphData}
                layout={{
                  margin: { l: 20, r: 20, t: 20, b: 20 },
                  xaxis: { visible: false, range: [-1.45, 1.45] },
                  yaxis: { visible: false, range: [-1.45, 1.45] },
                }}
              />
            </GlassCard>
          </div>

          {/* Exactly Five Task Fingerprint Cards */}
          <div>
            <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold mb-3">
              Selected Five Task Behavioral Fingerprints ({behaviorspace.fingerprints.length} / 5)
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-4">
              {behaviorspace.fingerprints.map((fp) => (
                <GlassCard key={fp.task_id} glow="violet">
                  <div className="flex items-center justify-between gap-2">
                    <span className="px-2.5 py-0.5 rounded-lg bg-[#00D4FF]/15 text-[#00D4FF] font-mono text-xs font-bold">
                      {fp.task_id}
                    </span>
                    <StatusBadge status={fp.novelty_status} />
                  </div>
                  <div className="text-[11px] font-mono text-[#A855F7] mt-2 uppercase">{fp.category}</div>
                  <h3 className="text-base font-bold text-white mt-0.5">{fp.feature_title}</h3>

                  <div className="mt-3 space-y-2 text-xs">
                    <div>
                      <span className="text-slate-400 font-semibold">Inputs:</span>{' '}
                      <span className="font-mono text-slate-200">{fp.inputs.join(' · ')}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 font-semibold">Outputs:</span>{' '}
                      <span className="font-mono text-slate-200">{fp.outputs.join(' · ')}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 font-semibold">Business Rules:</span>
                      <div className="flex flex-wrap gap-1 mt-1">
                        {fp.rules.slice(0, 4).map((r, i) => (
                          <span key={i} className="px-2 py-0.5 rounded bg-slate-900 border border-slate-700 font-mono text-[10px] text-slate-300">
                            {r}
                          </span>
                        ))}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-400 font-semibold">State & Interactions:</span>{' '}
                      <span className="text-slate-300">{[...fp.state_changes, ...fp.interactions].join(', ')}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 font-semibold">Error Handling:</span>{' '}
                      <span className="text-slate-300">{fp.error_handling[0]}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 font-semibold">Compatibility:</span>{' '}
                      <span className="text-slate-300">{fp.compatibility_requirements[0]}</span>
                    </div>
                  </div>

                  <details className="mt-3 text-xs">
                    <summary className="cursor-pointer text-[#00D4FF] font-semibold">
                      Acceptance Criteria ({fp.acceptance_criteria.length})
                    </summary>
                    <ul className="list-disc pl-4 mt-1.5 space-y-1 text-slate-300">
                      {fp.acceptance_criteria.map((ac, idx) => (
                        <li key={idx}>{ac}</li>
                      ))}
                    </ul>
                  </details>
                </GlassCard>
              ))}
            </div>
          </div>

          {/* Pairwise Comparison Breakdown */}
          <GlassCard>
            <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold mb-3">
              Pairwise Behavioral Comparison Inspector
            </div>
            <div className="flex flex-wrap gap-2 mb-4">
              {behaviorspace.pairwise_comparisons.map((p, idx) => (
                <button
                  key={`${p.task_a}-${p.task_b}`}
                  onClick={() => setSelectedPairIdx(idx)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-mono border ${
                    selectedPairIdx === idx
                      ? 'bg-[#00D4FF]/20 border-[#00D4FF] text-[#00D4FF]'
                      : 'bg-slate-900 border-slate-800 text-slate-300'
                  }`}
                >
                  {p.task_a} vs {p.task_b} ({(p.diversity_score * 100).toFixed(0)}%)
                </button>
              ))}
            </div>
            {behaviorspace.pairwise_comparisons[selectedPairIdx] && (() => {
              const pair = behaviorspace.pairwise_comparisons[selectedPairIdx];
              return (
                <div className="p-4 rounded-xl bg-[#040919] border border-slate-800 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center gap-4 font-mono">
                    <span className="text-[#00FF88]">Diversity: {(pair.diversity_score * 100).toFixed(1)}%</span>
                    <span className="text-[#00D4FF]">Structural Sim: {(pair.structural_similarity * 100).toFixed(1)}%</span>
                    <span className="text-[#A855F7]">Lexical Sim: {(pair.lexical_similarity * 100).toFixed(1)}%</span>
                    <StatusBadge status={pair.flagged_superficial ? 'warning' : 'passed'} label={pair.flagged_superficial ? 'REVIEW OVERLAP' : 'GENUINELY DISTINCT'} />
                  </div>
                  <p className="text-slate-200">{pair.explanation}</p>
                  <div className="text-slate-400">
                    Distinct dimensions: <span className="text-slate-200">{pair.distinct_aspects.join(' · ') || 'None'}</span>
                  </div>
                </div>
              );
            })()}
          </GlassCard>
        </>
      )}
    </div>
  );
};
