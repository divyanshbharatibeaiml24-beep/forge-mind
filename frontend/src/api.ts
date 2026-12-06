async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const resp = await fetch(url, {
    headers: options?.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    try {
      const err = await resp.json();
      msg = err.detail || err.message || msg;
    } catch {
      msg = await resp.text();
    }
    throw new Error(msg);
  }
  return resp.json();
}

export const api = {
  getHealth: () => request<any>('/api/health'),
  getState: () => request<any>('/api/state'),

  cloneRepo: (repository_url: string, ref?: string) =>
    request<any>('/api/repo/clone', { method: 'POST', body: JSON.stringify({ repository_url, ref: ref || null }) }),

  uploadZip: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<any>('/api/repo/upload-zip', { method: 'POST', body: fd });
  },

  loadSampleRepo: () => request<any>('/api/repo/load-sample', { method: 'POST' }),
  checkoutRef: (ref: string) => request<any>('/api/repo/checkout', { method: 'POST', body: JSON.stringify({ ref }) }),
  runBaseline: () => request<any>('/api/repo/baseline', { method: 'POST' }),
  readRepoFile: (path: string) => request<{ path: string; content: string; lines: number }>(`/api/repo/file?path=${encodeURIComponent(path)}`),

  runRepoDNA: () => request<any>('/api/repodna/run', { method: 'POST' }),
  runNeedFinder: (use_llm: boolean) => request<any>('/api/needfinder/run', { method: 'POST', body: JSON.stringify({ use_llm }) }),
  rescoreCandidates: (weights: Record<string, number>) =>
    request<any>('/api/needfinder/rescore', { method: 'POST', body: JSON.stringify({ weights }) }),
  runNovelty: () => request<any>('/api/novelty/run', { method: 'POST' }),
  overrideNovelty: (candidate_id: string, status: string, reason: string) =>
    request<any>('/api/novelty/override', { method: 'POST', body: JSON.stringify({ candidate_id, status, reason }) }),

  runBehaviorSpace: () => request<any>('/api/behaviorspace/run', { method: 'POST' }),

  runProofEngineAll: (use_llm: boolean, run_mutations: boolean) =>
    request<any>('/api/proofengine/run', { method: 'POST', body: JSON.stringify({ use_llm, run_mutations }) }),
  runProofEngineTask: (task_id: string, use_llm: boolean, run_mutations: boolean) =>
    request<any>(`/api/proofengine/run/${task_id}`, { method: 'POST', body: JSON.stringify({ use_llm, run_mutations }) }),
  updateProofTask: (task_id: string, reference_patch: string, feature_test_code: string, run_mutations: boolean) =>
    request<any>(`/api/proofengine/update/${task_id}`, {
      method: 'POST',
      body: JSON.stringify({ reference_patch, feature_test_code, run_mutations }),
    }),

  runTrustGateAll: () => request<any>('/api/trustgate/run', { method: 'POST' }),
  runTrustGateTask: (task_id: string) => request<any>(`/api/trustgate/run/${task_id}`, { method: 'POST' }),

  runFullPipeline: (use_llm: boolean, run_mutations: boolean) =>
    request<any>('/api/pipeline/run-all', { method: 'POST', body: JSON.stringify({ use_llm, run_mutations }) }),

  listPackageFiles: (task_id: string) => request<{ task_id: string; files: Array<{ path: string; size: number }> }>(`/api/packages/${task_id}/files`),
  readPackageFile: (task_id: string, path: string) => request<{ path: string; content: string }>(`/api/packages/${task_id}/file?path=${encodeURIComponent(path)}`),

  getEvidenceReport: () => request<any>('/api/reports/evidence'),

  getNvidiaSettings: () => request<any>('/api/settings/nvidia'),
  updateNvidiaSettings: (payload: any) => request<any>('/api/settings/nvidia', { method: 'POST', body: JSON.stringify(payload) }),
  testNvidiaConnection: () => request<any>('/api/settings/nvidia/test', { method: 'POST' }),
  resetWorkspace: () => request<any>('/api/settings/reset', { method: 'POST' }),
};
