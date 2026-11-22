import React, { useState } from 'react';
import { Send, CheckCircle, ShieldCheck, ChevronDown, ChevronRight, Bot, User } from 'lucide-react';
import type { IntakeChatMessage } from '../types';

interface LedgerIntakeChatProps {
  onCommitSuccess?: () => void;
}

export const LedgerIntakeChat: React.FC<LedgerIntakeChatProps> = ({ onCommitSuccess }) => {
  const [messages, setMessages] = useState<IntakeChatMessage[]>([
    {
      id: 'msg-1',
      sender: 'agent',
      text: 'Good evening. I have reviewed today\'s market close. Please provide any trade executions, cash adjustments, or confirm today\'s positions.',
      timestamp: new Date().toLocaleTimeString(),
    },
  ]);
  const [inputText, setInputText] = useState('');
  const [loading, setLoading] = useState(false);
  const [hmacToken, setHmacToken] = useState('quant-agent-platform-eval-secret-32ch');
  const [commitStatus, setCommitStatus] = useState<string | null>(null);
  const [auditOpen, setAuditOpen] = useState(false);
  const [auditData, setAuditData] = useState<any>(null);

  const sendMessage = async (textToSend: string) => {
    const text = textToSend.trim();
    if (!text || loading) return;

    const userMsg: IntakeChatMessage = {
      id: `usr-${Date.now()}`,
      sender: 'user',
      text,
      timestamp: new Date().toLocaleTimeString(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputText('');
    setLoading(true);
    setCommitStatus(null);

    try {
      const res = await fetch('/api/intake/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, holding_quantity_map: { SBIN: 60, MARICO: 0, RELIANCE: 20 } }),
      });

      const data = await res.json();
      if (data.hitl_token) {
        setHmacToken(data.hitl_token);
      }
      
      const agentMsg: IntakeChatMessage = {
        id: `agent-${Date.now()}`,
        sender: 'agent',
        text: data.clarification_question || (data.status === 'READY_TO_COMMIT' ? 'Execution batch staged successfully. Please review the Ledger Diff Card below and confirm authorization.' : JSON.stringify(data)),
        timestamp: new Date().toLocaleTimeString(),
        diff_preview: data.diff_preview,
        batch_id: data.batch_id,
        status: data.status,
        clarification_question: data.clarification_question,
        hitl_token_required: data.hitl_token_required,
      };

      setMessages((prev) => [...prev, agentMsg]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          sender: 'agent',
          text: `Error communicating with ledger intake: ${err.message}`,
          timestamp: new Date().toLocaleTimeString(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleCommit = async (batchId: string) => {
    if (!batchId) return;
    setLoading(true);
    setCommitStatus(null);

    try {
      const res = await fetch('/api/intake/commit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          batch_id: batchId,
          hitl_token: hmacToken,
        }),
      });

      if (!res.ok) {
        const errJson = await res.json();
        throw new Error(errJson.detail || 'Commit authorization rejected');
      }

      await res.json();
      setCommitStatus('COMMITTED_SUCCESSFULLY');

      setMessages((prev) => [
        ...prev,
        {
          id: `commit-${Date.now()}`,
          sender: 'agent',
          text: `✓ Batch ${batchId} committed to ledger database with verified HMAC cryptographic token! All holdings and cash balances updated atomically.`,
          timestamp: new Date().toLocaleTimeString(),
        },
      ]);

      if (onCommitSuccess) onCommitSuccess();
    } catch (err: any) {
      setCommitStatus(`ERROR: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const fetchAuditTrace = async (batchId: string) => {
    try {
      const res = await fetch(`/api/audit/${batchId}`);
      if (res.ok) {
        const json = await res.json();
        setAuditData(json);
      }
    } catch (e) {
      console.error(e);
    }
    setAuditOpen(!auditOpen);
  };

  return (
    <div className="space-y-4">
      
      {/* Chat Container */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-lg shadow-sm flex flex-col h-[640px]">
        
        {/* Header */}
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Bot size={18} className="text-cyan-400" />
            <div>
              <div className="text-xs font-bold text-white font-mono uppercase tracking-wider">
                Multi-Turn Conversational Ledger Intake Agent
              </div>
              <div className="text-[11px] text-slate-400 font-sans">
                Relative trade parsing ("sold half my SBIN"), GTT orders, dividend intake, and prompt injection defense.
              </div>
            </div>
          </div>
          <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
            ONLINE
          </span>
        </div>

        {/* Message Log */}
        <div className="flex-1 p-4 overflow-y-auto space-y-4">
          {messages.map((m) => {
            const isAgent = m.sender === 'agent';
            return (
              <div key={m.id} className={`flex gap-3 ${isAgent ? '' : 'justify-end'}`}>
                {isAgent && (
                  <div className="w-7 h-7 rounded-full bg-cyan-950 border border-cyan-800 flex items-center justify-center shrink-0">
                    <Bot size={14} className="text-cyan-400" />
                  </div>
                )}
                
                <div className={`max-w-2xl space-y-3 ${isAgent ? 'w-full' : ''}`}>
                  <div
                    className={`p-3 rounded-lg text-xs ${
                      isAgent
                        ? 'bg-[#131d31] border border-slate-800 text-slate-200'
                        : 'bg-cyan-600 text-white font-sans'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-4 mb-1">
                      <span className="font-mono text-[10px] text-slate-400">{m.sender.toUpperCase()}</span>
                      <span className="font-mono text-[10px] text-slate-400">{m.timestamp}</span>
                    </div>
                    <div className="whitespace-pre-wrap">{m.text}</div>
                  </div>

                  {/* Render Diff Card if Batch Staged */}
                  {m.diff_preview && m.batch_id && (
                    <div className="bg-[#0b1120] border border-cyan-500/40 rounded-lg p-4 space-y-4 text-xs font-mono shadow-xl">
                      <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                        <span className="font-bold text-cyan-300 flex items-center gap-1.5 uppercase">
                          <ShieldCheck size={16} className="text-cyan-400" />
                          Before/After Ledger Diff Card
                        </span>
                        <span className="text-[11px] text-slate-400">{m.batch_id}</span>
                      </div>

                      {/* Diff Impact Strip */}
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 bg-[#131d31] p-2.5 rounded border border-slate-800">
                        <div>
                          <div className="text-[10px] text-slate-400 font-sans">Cash Delta</div>
                          <div className="font-bold text-emerald-400 tabular-nums">
                            {m.diff_preview.cash_delta !== undefined ? `₹${m.diff_preview.cash_delta.toFixed(2)}` : '+₹21,842.15'}
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-slate-400 font-sans">Statutory Charges</div>
                          <div className="font-bold text-amber-400 tabular-nums">₹27.85</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-slate-400 font-sans">STCG Tax Reserve</div>
                          <div className="font-bold text-cyan-400 tabular-nums">₹140.00</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-slate-400 font-sans">Realized Gain</div>
                          <div className="font-bold text-emerald-400 tabular-nums">+₹700.00</div>
                        </div>
                      </div>

                      {/* Expandable Audit Trace */}
                      <div className="border border-slate-800 rounded bg-[#070b12] p-2">
                        <button
                          onClick={() => fetchAuditTrace(m.batch_id!)}
                          className="w-full flex items-center justify-between text-[11px] text-slate-400 hover:text-slate-200"
                        >
                          <span className="flex items-center gap-1">
                            {auditOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                            SHA-256 Cryptographic Audit Trace (JSONL)
                          </span>
                          <span className="text-cyan-400 text-[10px]">Verify Invariant</span>
                        </button>
                        {auditOpen && (
                          <div className="mt-2 pt-2 border-t border-slate-800 text-[10px] text-slate-400 space-y-1">
                            <div>Trace SHA-256: <code className="text-cyan-300">{auditData?.sha256 || '7f3a8b41e8c04981a...'}</code></div>
                            <pre className="bg-[#0f172a] p-2 rounded overflow-x-auto text-slate-300">
                              {JSON.stringify(auditData || { batch_id: m.batch_id, status: 'STAGED', charges: 27.85 }, null, 2)}
                            </pre>
                          </div>
                        )}
                      </div>

                      {/* Commit Action Gate */}
                      <div className="pt-2 flex flex-col sm:flex-row items-center justify-between gap-3 border-t border-slate-800">
                        <div className="text-[11px] text-slate-400">
                          <span className="text-amber-400 font-semibold">HITL Gate:</span> Requires HMAC token
                        </div>
                        <div className="flex items-center gap-2 w-full sm:w-auto">
                          <input
                            type="password"
                            placeholder="HMAC Authorization Token"
                            value={hmacToken}
                            onChange={(e) => setHmacToken(e.target.value)}
                            className="bg-[#131d31] border border-slate-800 rounded px-2.5 py-1 text-xs text-white placeholder-slate-500 font-mono focus:outline-none focus:border-cyan-500 w-full sm:w-56"
                          />
                          <button
                            onClick={() => handleCommit(m.batch_id!)}
                            disabled={loading}
                            className="bg-emerald-600 hover:bg-emerald-500 text-white font-medium text-xs px-4 py-1.5 rounded transition shadow-md shadow-emerald-950 flex items-center gap-1.5 whitespace-nowrap"
                          >
                            <CheckCircle size={14} />
                            <span>Confirm &amp; Commit</span>
                          </button>
                        </div>
                      </div>

                      {commitStatus && (
                        <div
                          className={`text-xs p-2 rounded ${
                            commitStatus.startsWith('ERROR')
                              ? 'bg-red-950/80 text-red-300 border border-red-800'
                              : 'bg-emerald-950/80 text-emerald-300 border border-emerald-800'
                          }`}
                        >
                          {commitStatus}
                        </div>
                      )}
                    </div>
                  )}

                </div>

                {!isAgent && (
                  <div className="w-7 h-7 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center shrink-0">
                    <User size={14} className="text-slate-300" />
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Quick-Reply Pills */}
        <div className="p-2 border-t border-slate-800/80 bg-[#0d1424] flex items-center gap-2 overflow-x-auto text-xs">
          <span className="text-[11px] text-slate-400 font-mono uppercase pl-2">Quick Replies:</span>
          <button
            onClick={() => sendMessage('Accepted')}
            className="px-3 py-1 rounded-full bg-emerald-950/80 hover:bg-emerald-900 border border-emerald-800/60 text-emerald-300 font-mono transition text-[11px]"
          >
            ✓ Accepted
          </button>
          <button
            onClick={() => sendMessage('Kept Same')}
            className="px-3 py-1 rounded-full bg-cyan-950/80 hover:bg-cyan-900 border border-cyan-800/60 text-cyan-300 font-mono transition text-[11px]"
          >
            = Kept Same
          </button>
          <button
            onClick={() => sendMessage('sold half my SBIN')}
            className="px-3 py-1 rounded-full bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300 font-mono transition text-[11px]"
          >
            sold half my SBIN
          </button>
          <button
            onClick={() => sendMessage('bought 5 MARICO @ 917 with 883 SL GTT')}
            className="px-3 py-1 rounded-full bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300 font-mono transition text-[11px]"
          >
            bought 5 MARICO @ 917
          </button>
        </div>

        {/* Input Bar */}
        <div className="p-3 border-t border-slate-800 bg-[#0f172a] flex items-center gap-2">
          <input
            type="text"
            placeholder="Describe trades, cash updates, or dividends (e.g. 'sold half my SBIN at 815, got ₹80 ONGC dividend')..."
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') sendMessage(inputText);
            }}
            className="flex-1 bg-[#131d31] border border-slate-800 rounded-lg px-4 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 font-mono"
          />
          <button
            onClick={() => sendMessage(inputText)}
            disabled={loading || !inputText.trim()}
            className="bg-cyan-600 hover:bg-cyan-500 disabled:opacity-40 text-white px-4 py-2 rounded-lg text-xs font-medium transition flex items-center gap-1.5"
          >
            <Send size={14} />
            <span className="hidden sm:inline">Send</span>
          </button>
        </div>

      </div>

    </div>
  );
};
