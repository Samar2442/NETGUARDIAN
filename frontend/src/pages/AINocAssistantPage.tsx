import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { Badge } from '../components/common/Badge';
import { Bot, Send, ShieldCheck, AlertTriangle, Wrench, FileSearch } from 'lucide-react';

interface ChatEntry {
  id: string;
  question: string;
  answer: string;
  intent: string;
  status: string;
  tools_invoked: string[];
  evidence_ids: string[];
  provider: string;
  fallback_used: boolean;
  timestamp: string;
}

const SUGGESTED_QUESTIONS = [
  "Summarize today's network health.",
  'Which devices are currently experiencing problems?',
  'Why is the IT department network degraded?',
  'Which remediation proposals are awaiting approval?',
  'Explain the latest configuration drift.',
  'Show similar incidents from the past.',
];

export const AINocAssistantPage: React.FC = () => {
  const [question, setQuestion] = useState('');
  const [history, setHistory] = useState<ChatEntry[]>([]);
  const [toolsInfo, setToolsInfo] = useState<any | null>(null);
  const [anomalies, setAnomalies] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.getAiTools().catch(() => null),
      api.getAiAnomalies(24).catch(() => null),
    ]).then(([tools, anom]) => {
      setToolsInfo(tools);
      setAnomalies(anom);
    });
  }, []);

  const submitQuestion = async (qText: string) => {
    const trimmed = qText.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.askAiAssistant({ question: trimmed });
      setHistory((prev) => [
        {
          id: res.investigation_id || String(Date.now()),
          question: trimmed,
          answer: res.answer,
          intent: res.intent,
          status: res.status,
          tools_invoked: res.tools_invoked || [],
          evidence_ids: res.evidence_ids || [],
          provider: res.provider || 'LOCAL_EVIDENCE_ENGINE',
          fallback_used: Boolean(res.fallback_used),
          timestamp: res.timestamp || new Date().toISOString(),
        },
        ...prev,
      ]);
      setQuestion('');
    } catch (err: any) {
      setError(err?.message || 'Failed to query AI NOC Assistant.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5">
        <div>
          <div className="flex items-center space-x-3">
            <Bot className="w-5 h-5 text-cyan-500" />
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">AI NOC Copilot &amp; Network Investigation Assistant</h1>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Evidence-grounded operational assistant. Read-only controlled tools with mandatory human approval for all remediations.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="info">{toolsInfo?.provider || 'LOCAL_EVIDENCE_ENGINE'}</Badge>
          <Badge variant="success">HUMAN-IN-THE-LOOP</Badge>
        </div>
      </div>

      {/* Prompt Input & Quick Queries */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-5 space-y-4">
        <div className="flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => submitQuestion(q)}
              disabled={loading}
              className="text-xs font-mono px-2.5 py-1.5 rounded border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-slate-700 dark:text-slate-300 hover:border-cyan-500 transition-colors"
            >
              {q}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitQuestion(question);
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about incidents, root causes, configuration drift, service SLA, or pending remediations..."
            className="flex-1 px-3 py-2 text-sm rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:border-cyan-500"
          />
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="px-4 py-2 rounded bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-xs font-mono flex items-center gap-2"
          >
            <Send className="w-3.5 h-3.5" />
            <span>{loading ? 'Analyzing...' : 'Investigate'}</span>
          </button>
        </form>

        {error && (
          <div className="p-3 rounded bg-rose-950/30 border border-rose-700/50 text-xs font-mono text-rose-400 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Conversation & Evidence Feed */}
        <div className="lg:col-span-2 space-y-4">
          <h2 className="text-xs font-mono uppercase text-slate-600 dark:text-slate-400 font-bold flex items-center gap-2">
            <FileSearch className="w-4 h-4 text-cyan-500" />
            <span>Grounded Investigation History</span>
          </h2>
          {history.length === 0 ? (
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-8 text-center text-xs font-mono text-slate-500">
              Submit an operational question above to invoke controlled NOC investigation tools.
            </div>
          ) : (
            history.map((item) => (
              <div
                key={item.id}
                className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="text-sm font-semibold text-slate-900 dark:text-white">{item.question}</div>
                  <Badge variant={item.status === 'GROUNDED' ? 'success' : 'warning'}>{item.status}</Badge>
                </div>
                <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed whitespace-pre-wrap">
                  {item.answer}
                </p>
                <div className="flex flex-wrap gap-1.5 text-[11px] font-mono">
                  <span className="text-slate-500">Tools:</span>
                  {item.tools_invoked.map((t) => (
                    <Badge key={t} variant="info">{t}</Badge>
                  ))}
                </div>
                {item.evidence_ids.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 text-[11px] font-mono">
                    <span className="text-slate-500">Citations:</span>
                    {item.evidence_ids.slice(0, 10).map((eid) => (
                      <Badge key={eid} variant="neutral">{eid}</Badge>
                    ))}
                  </div>
                )}
                <div className="text-[10px] font-mono text-slate-500 flex items-center justify-between pt-2 border-t border-slate-200 dark:border-slate-800">
                  <span>Provider: {item.provider}{item.fallback_used ? ' (fallback)' : ''}</span>
                  <span>{new Date(item.timestamp).toLocaleString()}</span>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Governance, Tools & Anomaly Summary */}
        <div className="space-y-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 space-y-2">
            <div className="text-xs font-mono uppercase font-bold text-slate-700 dark:text-slate-300 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-500" />
              <span>AI Safety Boundaries</span>
            </div>
            <ul className="text-xs text-slate-600 dark:text-slate-400 space-y-1 list-disc list-inside">
              <li>Read-only tools by default; RBAC enforced per tool.</li>
              <li>No arbitrary CLI, SQL, or autonomous production changes.</li>
              <li>Secrets &amp; credentials redacted before model calls.</li>
              <li>Returns INSUFFICIENT_EVIDENCE when telemetry is absent.</li>
            </ul>
          </div>

          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 space-y-2">
            <div className="text-xs font-mono uppercase font-bold text-slate-700 dark:text-slate-300 flex items-center gap-2">
              <Wrench className="w-4 h-4 text-cyan-500" />
              <span>Controlled Tools ({toolsInfo?.tools?.length ?? 0})</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(toolsInfo?.tools || []).map((t: any) => (
                <Badge key={t.name} variant={t.authorized ? 'neutral' : 'danger'}>
                  {t.name}
                </Badge>
              ))}
            </div>
          </div>

          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-4 space-y-2">
            <div className="text-xs font-mono uppercase font-bold text-slate-700 dark:text-slate-300">
              Anomaly Intelligence ({anomalies?.model_version || 'stat-zscore-v1.0'})
            </div>
            <div className="text-xs font-mono text-slate-500">
              Detected anomalies (24h): {anomalies?.count ?? 0}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
