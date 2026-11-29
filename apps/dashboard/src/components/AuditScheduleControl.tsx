import React, { useEffect, useState } from 'react';
import { Clock, CheckCircle2, AlertCircle, X } from 'lucide-react';
import { apiUrl } from '../lib/api';

interface AuditScheduleControlProps {
  onClose?: () => void;
}

export const AuditScheduleControl: React.FC<AuditScheduleControlProps> = ({ onClose }) => {
  const [hour, setHour] = useState<number>(16);
  const [minute, setMinute] = useState<number>(5);
  const [days, setDays] = useState<string>('1-5');
  const [authToken, setAuthToken] = useState<string>('');
  const [mode, setMode] = useState<string>('loading');
  const [cronUtc, setCronUtc] = useState<string>('35 10 * * 1-5');
  const [saving, setSaving] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  useEffect(() => {
    const loadSchedule = async () => {
      try {
        const res = await fetch(apiUrl('/api/scheduler/schedule'));
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        setHour(Number(data.hour ?? 16));
        setMinute(Number(data.minute ?? 5));
        setDays(String(data.days ?? '1-5'));
        setMode(String(data.mode ?? 'local'));
        setCronUtc(String(data.cron_utc ?? '35 10 * * 1-5'));
      } catch (err: any) {
        setMode('unavailable');
        setStatusMsg({ type: 'err', text: err.message || 'Could not load schedule' });
      }
    };
    loadSchedule();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    try {
      const res = await fetch(apiUrl('/api/scheduler/schedule'), {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          ...(authToken.trim() ? { Authorization: `Bearer ${authToken.trim()}` } : {}),
        },
        body: JSON.stringify({ hour, minute, days }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      setCronUtc(data.cron_utc);
      setStatusMsg({
        type: 'ok',
        text: `Updated to ${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')} IST (UTC cron: ${data.cron_utc})`,
      });
    } catch (err: any) {
      setStatusMsg({ type: 'err', text: err.message || 'Update failed' });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-[#0f172a] border border-slate-700 rounded-xl p-4 w-80 shadow-2xl space-y-3 text-xs">
      <div className="flex items-center justify-between border-b border-slate-800 pb-2">
        <div className="flex items-center gap-2 font-mono font-bold text-cyan-300">
          <Clock size={14} />
          <span>Audit Schedule (IST)</span>
        </div>
        {onClose && (
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-white transition"
            aria-label="Close schedule settings"
          >
            <X size={14} />
          </button>
        )}
      </div>

      <div className="text-[11px] text-slate-400 font-mono">
        Mode: <span className="text-slate-200">{mode}</span> • UTC: <span className="text-slate-200">{cronUtc}</span>
      </div>

      <form onSubmit={handleSave} className="space-y-2.5">
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">Hour (0–23 IST)</label>
            <input
              type="number"
              min={0}
              max={23}
              value={hour}
              onChange={(e) => setHour(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1.5 font-mono text-white"
            />
          </div>
          <div>
            <label className="block text-[10px] font-mono text-slate-400 mb-1">Minute (0–59)</label>
            <input
              type="number"
              min={0}
              max={59}
              value={minute}
              onChange={(e) => setMinute(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1.5 font-mono text-white"
            />
          </div>
        </div>

        <div>
          <label className="block text-[10px] font-mono text-slate-400 mb-1">Days (Cron)</label>
          <select
            value={days}
            onChange={(e) => setDays(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1.5 font-mono text-white"
          >
            <option value="1-5">Mon–Fri (1-5)</option>
            <option value="*">Every Day (*)</option>
          </select>
        </div>

        <div>
          <label className="block text-[10px] font-mono text-slate-400 mb-1">Scheduler Auth Token</label>
          <input
            type="password"
            value={authToken}
            onChange={(e) => setAuthToken(e.target.value)}
            placeholder="SCHEDULER_AUTH_TOKEN"
            className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1.5 font-mono text-white"
          />
        </div>

        <button
          type="submit"
          disabled={saving}
          className="w-full py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white font-bold font-mono transition"
        >
          {saving ? 'Updating...' : 'Update Schedule'}
        </button>
      </form>

      {statusMsg && (
        <div
          className={`flex items-start gap-1.5 p-2 rounded text-[11px] font-mono ${
            statusMsg.type === 'ok'
              ? 'bg-emerald-950/60 text-emerald-300 border border-emerald-800/60'
              : 'bg-red-950/60 text-red-300 border border-red-800/60'
          }`}
        >
          {statusMsg.type === 'ok' ? <CheckCircle2 size={13} className="shrink-0 mt-0.5" /> : <AlertCircle size={13} className="shrink-0 mt-0.5" />}
          <span>{statusMsg.text}</span>
        </div>
      )}
    </div>
  );
};
