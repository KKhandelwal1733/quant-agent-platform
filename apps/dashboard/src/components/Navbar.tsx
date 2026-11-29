import React, { useState } from 'react';
import { Activity, ShieldCheck, Database, FileSpreadsheet, Bot, UploadCloud, TrendingUp, BookOpen, Clock } from 'lucide-react';
import { apiUrl } from '../lib/api';
import { AuditScheduleControl } from './AuditScheduleControl';

interface NavbarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  niftyLevel?: number;
  niftyChange?: number;
  onboardingComplete: boolean;
}

export const Navbar: React.FC<NavbarProps> = ({
  activeTab,
  setActiveTab,
  niftyLevel = 0.0,
  niftyChange = 0.0,
  onboardingComplete,
}) => {
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const tabs = [
    { id: 'scorecard', label: 'Scorecard & Flows', icon: Activity },
    { id: 'holdings', label: 'Holdings & Stop Matrix', icon: ShieldCheck },
    { id: 'recommendations', label: 'Recommendations & Signals', icon: TrendingUp },
    { id: 'paper', label: 'Paper Portfolio & Journal', icon: BookOpen },
    { id: 'model', label: '60D Replay & Monte Carlo', icon: Database },
    { id: 'intake', label: 'Ledger Intake Chat', icon: Bot },
    { id: 'onboarding', label: 'Onboarding Wizard', icon: UploadCloud },
  ];

  return (
    <header className="border-b border-slate-800 bg-[#0f172a]/95 sticky top-0 z-50 backdrop-blur">
      <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-4">
        
        {/* Brand & Market Status */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse"></span>
            <span className="font-mono font-bold tracking-tight text-white text-base">QUANT<span className="text-cyan-400">AGENT</span></span>
          </div>
          <div className="hidden sm:flex items-center gap-2 pl-3 border-l border-slate-800 text-xs font-mono">
            <span className="text-slate-400">NIFTY 50:</span>
            <span className="text-white font-semibold tabular-nums">{niftyLevel.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
            <span className={`tabular-nums ${niftyChange >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
              ({niftyChange >= 0 ? '+' : ''}{niftyChange}%)
            </span>
            <span className="px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20 text-[10px]">
              VIX 14.20
            </span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="flex items-center gap-1 overflow-x-auto">
          {tabs.map((t) => {
            const Icon = t.icon;
            const isActive = activeTab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors whitespace-nowrap ${
                  isActive
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                }`}
              >
                <Icon size={14} />
                <span>{t.label}</span>
                {t.id === 'onboarding' && !onboardingComplete && (
                  <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-ping"></span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Schedule Settings & Excel Export */}
        <div className="flex items-center gap-2 relative">
          <button
            onClick={() => setScheduleOpen((v) => !v)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-mono bg-slate-800/80 text-cyan-300 border border-slate-700 hover:bg-slate-700/80 transition-colors"
            title="Configure daily IST post-close audit schedule"
          >
            <Clock size={14} />
            <span className="hidden md:inline">Audit Schedule</span>
          </button>
          {scheduleOpen && (
            <div className="absolute right-0 top-10 z-50">
              <AuditScheduleControl onClose={() => setScheduleOpen(false)} />
            </div>
          )}
          <a
            href={apiUrl('/api/export/excel')}
            download="quant_platform_export.xlsx"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-mono bg-emerald-950/60 text-emerald-400 border border-emerald-800/60 hover:bg-emerald-900/40 transition-colors"
            title="Download full 11-tab audit spreadsheet"
          >
            <FileSpreadsheet size={14} />
            <span className="hidden md:inline">Export 11-Tab Excel</span>
          </a>
        </div>

      </div>
    </header>
  );
};
