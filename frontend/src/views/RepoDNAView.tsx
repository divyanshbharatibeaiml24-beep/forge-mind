import React, { useMemo, useState } from 'react';
import { Code2, Cpu, FileCode, FolderTree, Network, Play, Search } from 'lucide-react';
import { api } from '../api';
import { RepoDNAReport } from '../types';
import { PlotlyChart } from '../components/PlotlyChart';
import { GlassCard, SectionHeader, StatusBadge } from '../components/SharedUI';

const TreeNode: React.FC<{
  node: any;
  depth?: number;
  selectedFile: string;
  onSelectFile: (p: string) => void;
}> = ({ node, depth = 0, selectedFile, onSelectFile }) => {
  const [open, setOpen] = useState(depth < 2);
  if (!node) return null;
  if (node.type === 'directory') {
    return (
      <div>
        <button
          onClick={() => setOpen(!open)}
          className="w-full text-left px-2 py-1 rounded-lg hover:bg-slate-800/70 text-xs font-mono text-slate-300 flex items-center gap-1.5"
          style={{ paddingLeft: `${depth * 12 + 8}px` }}
        >
          <span className="text-[#00D4FF]">{open ? '▾' : '▸'}</span>
          <span className="font-semibold">{node.name}/</span>
        </button>
        {open &&
          (node.children || []).map((c: any) => (
            <TreeNode
              key={c.path}
              node={c}
              depth={depth + 1}
              selectedFile={selectedFile}
              onSelectFile={onSelectFile}
            />
          ))}
      </div>
    );
  }
  const active = selectedFile === node.path;
  return (
    <button
      onClick={() => onSelectFile(node.path)}
      className={`w-full text-left px-2 py-1 rounded-lg text-xs font-mono truncate flex items-center gap-1.5 ${
        active ? 'bg-[#00D4FF]/20 text-[#00D4FF] border border-[#00D4FF]/40' : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
      }`}
      style={{ paddingLeft: `${depth * 12 + 16}px` }}
    >
      <FileCode className="w-3.5 h-3.5 shrink-0" />
      <span className="truncate">{node.name}</span>
    </button>
  );
};

export const RepoDNAView: React.FC<{
  repodna?: RepoDNAReport | null;
  hasRepo: boolean;
  busy: boolean;
  onRunRepoDNA: () => void;
}> = ({ repodna, hasRepo, busy, onRunRepoDNA }) => {
  const [selectedFile, setSelectedFile] = useState('');
  const [fileContent, setFileContent] = useState('');
  const [apiSearch, setApiSearch] = useState('');
  const [tab, setTab] = useState<'explorer' | 'apis' | 'extensions' | 'behaviors'>('explorer');

  const openFile = async (path: string) => {
    setSelectedFile(path);
    try {
      const res = await api.readRepoFile(path);
      setFileContent(res.content);
    } catch (e: any) {
      setFileContent(`Error reading file: ${e.message}`);
    }
  };

  // Build circular NetworkX-style Plotly Dependency Graph
  const depGraphData = useMemo(() => {
    if (!repodna) return [];
    const internalMods = repodna.modules.map((m) => m.module);
    const nodesSet = new Set<string>(internalMods);
    const edges = repodna.dependencies.slice(0, 60);
    edges.forEach((e) => {
      nodesSet.add(e.source);
      nodesSet.add(e.target);
    });
    const nodes = Array.from(nodesSet);
    const pos: Record<string, { x: number; y: number }> = {};
    nodes.forEach((n, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(1, nodes.length);
      const r = internalMods.includes(n) ? 1.0 : 1.45;
      pos[n] = { x: r * Math.cos(angle), y: r * Math.sin(angle) };
    });

    const edgeX: Array<number | null> = [];
    const edgeY: Array<number | null> = [];
    edges.forEach((e) => {
      const p0 = pos[e.source];
      const p1 = pos[e.target];
      if (p0 && p1) {
        edgeX.push(p0.x, p1.x, null);
        edgeY.push(p0.y, p1.y, null);
      }
    });

    return [
      {
        x: edgeX,
        y: edgeY,
        mode: 'lines',
        line: { width: 1.3, color: 'rgba(0, 212, 255, 0.35)' },
        hoverinfo: 'none',
        showlegend: false,
      },
      {
        x: nodes.map((n) => pos[n].x),
        y: nodes.map((n) => pos[n].y),
        mode: 'markers+text',
        text: nodes.map((n) => n.split('.').slice(-2).join('.')),
        textposition: 'top center',
        textfont: { size: 10, color: '#e2e8f0', family: 'JetBrains Mono, monospace' },
        hovertext: nodes.map((n) => (internalMods.includes(n) ? `Internal Module: ${n}` : `External Dependency: ${n}`)),
        hoverinfo: 'text',
        marker: {
          size: nodes.map((n) => (internalMods.includes(n) ? 16 : 10)),
          color: nodes.map((n) => (internalMods.includes(n) ? '#00D4FF' : '#A855F7')),
          line: { color: '#040814', width: 1.5 },
        },
        showlegend: false,
      },
    ];
  }, [repodna]);

  const filteredApis = (repodna?.public_apis || []).filter(
    (s) =>
      !apiSearch.trim() ||
      s.name.toLowerCase().includes(apiSearch.toLowerCase()) ||
      s.file_path.toLowerCase().includes(apiSearch.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <SectionHeader
        icon={<Cpu className="w-6 h-6" />}
        eyebrow="Module 01 · Repository Intelligence Engine"
        title="RepoDNA Workspace"
        description="AST symbol extraction, NetworkX dependency mapping, test-to-component coverage, and evidence-linked extension points."
        actions={
          <button
            onClick={onRunRepoDNA}
            disabled={busy || !hasRepo}
            className="px-4 py-2 rounded-xl text-sm font-semibold bg-[#00D4FF] text-slate-950 hover:bg-[#00D4FF]/90 disabled:opacity-40 flex items-center gap-2"
          >
            <Play className="w-4 h-4 fill-current" />
            Analyze Repository DNA
          </button>
        }
      />

      {!repodna ? (
        <GlassCard className="text-center py-12">
          <Network className="w-10 h-10 text-[#A855F7] mx-auto mb-3" />
          <div className="text-base font-semibold text-white">RepoDNA has not analyzed this repository yet</div>
          <p className="text-xs text-slate-400 mt-1">
            Load a repository in Repository Manager, then click Analyze Repository DNA.
          </p>
        </GlassCard>
      ) : (
        <>
          {/* Architecture Summary + Dependency Graph */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            <GlassCard glow="violet">
              <div className="text-[11px] uppercase tracking-[0.16em] text-[#A855F7] font-semibold">
                Architecture Intelligence
              </div>
              <p className="text-sm text-slate-200 mt-2 leading-relaxed">{repodna.architecture_summary}</p>
              <div className="grid grid-cols-2 gap-3 mt-4">
                <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                  <div className="text-[10px] uppercase text-slate-400">Source Files</div>
                  <div className="text-xl font-mono font-bold text-white">{repodna.source_files.length}</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                  <div className="text-[10px] uppercase text-slate-400">Public APIs</div>
                  <div className="text-xl font-mono font-bold text-[#00D4FF]">{repodna.public_apis.length}</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                  <div className="text-[10px] uppercase text-slate-400">Extension Points</div>
                  <div className="text-xl font-mono font-bold text-[#00FF88]">{repodna.extension_points.length}</div>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                  <div className="text-[10px] uppercase text-slate-400">Test Files</div>
                  <div className="text-xl font-mono font-bold text-[#A855F7]">{repodna.test_files.length}</div>
                </div>
              </div>
              <div className="mt-4 space-y-1.5">
                {repodna.analysis_notes.map((n, i) => (
                  <div key={i} className="text-[11px] text-slate-400 flex items-start gap-1.5">
                    <span className="text-[#FFA500]">•</span>
                    <span>{n}</span>
                  </div>
                ))}
              </div>
            </GlassCard>

            <GlassCard className="xl:col-span-2">
              <div className="flex items-center justify-between mb-2">
                <div>
                  <div className="text-[11px] uppercase tracking-[0.16em] text-[#00D4FF] font-semibold">
                    NetworkX Dependency Visualization
                  </div>
                  <h3 className="text-base font-bold text-white">Module & External Import Graph</h3>
                </div>
                <div className="flex items-center gap-3 text-xs font-mono">
                  <span className="text-[#00D4FF]">● Internal</span>
                  <span className="text-[#A855F7]">● External</span>
                </div>
              </div>
              <PlotlyChart
                height={310}
                data={depGraphData}
                layout={{
                  margin: { l: 16, r: 16, t: 16, b: 16 },
                  xaxis: { visible: false },
                  yaxis: { visible: false },
                }}
              />
            </GlassCard>
          </div>

          {/* Sub-navigation Tabs */}
          <div className="flex flex-wrap gap-2">
            {[
              { id: 'explorer', label: 'Directory & Source Explorer' },
              { id: 'apis', label: `Public API Inventory (${repodna.public_apis.length})` },
              { id: 'extensions', label: `Extension Points (${repodna.extension_points.length})` },
              { id: 'behaviors', label: `Existing Behaviors & Tests (${repodna.existing_features.length})` },
            ].map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id as any)}
                className={`px-4 py-2 rounded-xl text-xs font-semibold transition ${
                  tab === t.id
                    ? 'bg-[#00D4FF] text-slate-950'
                    : 'bg-slate-900/70 text-slate-300 border border-slate-800 hover:border-[#00D4FF]/40'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {tab === 'explorer' && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <GlassCard className="max-h-[480px] overflow-y-auto">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#00D4FF] mb-3">
                  <FolderTree className="w-4 h-4" />
                  Repository Tree
                </div>
                <TreeNode
                  node={repodna.directory_tree}
                  selectedFile={selectedFile}
                  onSelectFile={openFile}
                />
              </GlassCard>

              <GlassCard className="lg:col-span-2">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2 text-xs font-mono text-[#00D4FF]">
                    <Code2 className="w-4 h-4" />
                    <span>{selectedFile || 'Select a file from the repository tree'}</span>
                  </div>
                </div>
                <pre className="p-4 rounded-xl bg-[#030713] border border-slate-800 text-xs font-mono text-slate-200 max-h-[410px] overflow-auto whitespace-pre">
                  {fileContent || '// Click any source, test, or config file on the left to inspect its contents.'}
                </pre>
              </GlassCard>
            </div>
          )}

          {tab === 'apis' && (
            <GlassCard>
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
                <h3 className="text-base font-bold text-white">Public Classes, Functions & Methods</h3>
                <div className="relative w-full sm:w-72">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    value={apiSearch}
                    onChange={(e) => setApiSearch(e.target.value)}
                    placeholder="Filter symbols or file paths..."
                    className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#040919] border border-slate-700 text-xs text-slate-200"
                  />
                </div>
              </div>
              <div className="max-h-[420px] overflow-y-auto space-y-2">
                {filteredApis.slice(0, 80).map((sym, i) => (
                  <div key={`${sym.file_path}-${sym.name}-${i}`} className="p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-mono font-bold text-[#00D4FF]">{sym.signature || sym.name}</span>
                      <button
                        onClick={() => {
                          setTab('explorer');
                          openFile(sym.file_path);
                        }}
                        className="text-[11px] font-mono text-[#A855F7] hover:underline"
                      >
                        {sym.file_path}:L{sym.line_start}
                      </button>
                    </div>
                    {sym.docstring && <p className="text-xs text-slate-400 mt-1">{sym.docstring}</p>}
                  </div>
                ))}
              </div>
            </GlassCard>
          )}

          {tab === 'extensions' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {repodna.extension_points.map((ep) => (
                <GlassCard key={ep.id}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-mono font-bold text-[#00FF88]">{ep.id} · {ep.kind.toUpperCase()}</span>
                    <span className="text-xs font-mono text-[#A855F7]">confidence {(ep.confidence * 100).toFixed(0)}%</span>
                  </div>
                  <h4 className="text-sm font-bold text-white mt-1.5">{ep.name}</h4>
                  <p className="text-xs text-slate-300 mt-1">{ep.rationale}</p>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-400">
                    <span>{ep.file_path}:L{ep.line_start}</span>
                    <span>{ep.related_tests.length} linked test file(s)</span>
                  </div>
                </GlassCard>
              ))}
            </div>
          )}

          {tab === 'behaviors' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {repodna.existing_features.map((ef) => (
                <GlassCard key={ef.id}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono text-[#00D4FF]">{ef.id}</span>
                    <StatusBadge status="passed" label={`${ef.related_tests.length} TEST FILES`} />
                  </div>
                  <h4 className="text-sm font-bold text-white mt-1.5">{ef.title}</h4>
                  <p className="text-xs text-slate-300 mt-1">{ef.summary}</p>
                  <div className="mt-2 text-[11px] font-mono text-slate-400">
                    Files: {ef.evidence_files.join(', ')}
                  </div>
                </GlassCard>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
};
