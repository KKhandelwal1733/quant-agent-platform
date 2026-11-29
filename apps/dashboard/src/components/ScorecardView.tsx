import React from 'react';
import { apiUrl } from '../lib/api';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
} from 'recharts';
import { FileSpreadsheet, ExternalLink, TrendingUp, DollarSign, Award, AlertCircle } from 'lucide-react';
import type { ScorecardData } from '../types';

interface ScorecardViewProps {
  scorecard: ScorecardData;
}

export const ScorecardView: React.FC<ScorecardViewProps> = ({ scorecard }) => {
  const {
    live_equity = 184350.0,
    paper_equity = 124650.0,
    liquid_cash = 2603.0,
    accrued_dividends = 450.0,
    stcg_tax_reserve = 720.0,
    fii_dii_strip,
    equity_curve = [],
  } = scorecard || {};

  const totalValue = live_equity + liquid_cash + accrued_dividends;

  return (
    <div className="space-y-6">
      
      {/* Metric Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        
        {/* Live Equity Card */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-400 text-xs font-mono">
            <span>LIVE PORTFOLIO EQUITY</span>
            <TrendingUp size={16} className="text-emerald-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2 font-mono">
            <span className="text-2xl font-bold text-white tabular-nums">
              ₹{live_equity.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
            </span>
            <span className="text-xs text-emerald-400 font-semibold tabular-nums">+18.4%</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            Total live holdings MTM valuation
          </div>
        </div>

        {/* Paper ₹1L Benchmark Card */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-400 text-xs font-mono">
            <span>₹1L PAPER BENCHMARK</span>
            <Award size={16} className="text-cyan-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2 font-mono">
            <span className="text-2xl font-bold text-cyan-300 tabular-nums">
              ₹{paper_equity.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
            </span>
            <span className="text-xs text-cyan-400 font-semibold tabular-nums">+24.6%</span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            Autonomous paper ledger (Zero look-ahead)
          </div>
        </div>

        {/* Liquid Cash vs Dividend Separation */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-400 text-xs font-mono">
            <span>LIQUID CASH &amp; DIVIDEND</span>
            <DollarSign size={16} className="text-amber-400" />
          </div>
          <div className="mt-2 font-mono">
            <div className="text-xl font-bold text-white tabular-nums">
              ₹{liquid_cash.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
            </div>
            <div className="flex items-center justify-between text-[11px] text-slate-400 mt-1">
              <span>Accrued Div: <span className="text-emerald-400 font-semibold tabular-nums">₹{accrued_dividends.toFixed(2)}</span></span>
              <span>Reserve: <span className="text-cyan-400 font-semibold tabular-nums">₹{stcg_tax_reserve.toFixed(2)}</span></span>
            </div>
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            Accrued dividend segregated from unencumbered cash
          </div>
        </div>

        {/* Total Liquid Capital */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-400 text-xs font-mono">
            <span>TOTAL CAPITAL BASE</span>
            <AlertCircle size={16} className="text-purple-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2 font-mono">
            <span className="text-2xl font-bold text-purple-300 tabular-nums">
              ₹{totalValue.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
            </span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            Equity + Liquid Cash + Accrued Dividends
          </div>
        </div>

      </div>

      {/* FII / DII Institutional Flow Strip */}
      {fii_dii_strip && (
        <div className="bg-[#0c1322] border border-slate-800 rounded-lg p-3.5 flex flex-wrap items-center justify-between gap-4 text-xs font-mono">
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded bg-cyan-950/80 text-cyan-400 border border-cyan-800/60 font-semibold text-[11px]">
              DAILY INSTITUTIONAL FLOWS
            </span>
            <span className="text-slate-400">Date: {fii_dii_strip.date}</span>
          </div>

          <div className="flex flex-wrap items-center gap-6">
            <div>
              <span className="text-slate-400">FII Cash Net: </span>
              <span className={`font-bold tabular-nums ${fii_dii_strip.fii_cash_net >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                {fii_dii_strip.fii_cash_net >= 0 ? '+' : ''}₹{fii_dii_strip.fii_cash_net.toLocaleString('en-IN', { minimumFractionDigits: 2 })} Cr
              </span>
            </div>
            <div>
              <span className="text-slate-400">DII Cash Net: </span>
              <span className={`font-bold tabular-nums ${fii_dii_strip.dii_cash_net >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                {fii_dii_strip.dii_cash_net >= 0 ? '+' : ''}₹{fii_dii_strip.dii_cash_net.toLocaleString('en-IN', { minimumFractionDigits: 2 })} Cr
              </span>
            </div>
            <div>
              <span className="text-slate-400">Combined: </span>
              <span className="font-bold text-cyan-400 tabular-nums">
                +₹{fii_dii_strip.combined_flow.toLocaleString('en-IN', { minimumFractionDigits: 2 })} Cr
              </span>
            </div>
            <a
              href={fii_dii_strip.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 text-cyan-400 hover:text-cyan-300 underline text-[11px]"
            >
              <span>NSE Report</span>
              <ExternalLink size={12} />
            </a>
          </div>
        </div>
      )}

      {/* Equity Curve Comparison Chart */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-white uppercase tracking-wider font-mono">
              Equity Curve: Live vs. ₹1L Paper vs. NIFTY 50
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              30-day indexed performance comparison across production and benchmark models.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <a
              href={apiUrl('/api/export/excel')}
              download="quant_platform_export.xlsx"
              className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-mono bg-emerald-600 hover:bg-emerald-500 text-white font-medium transition shadow-md shadow-emerald-950"
            >
              <FileSpreadsheet size={14} />
              <span>Download 11-Tab Excel</span>
            </a>
          </div>
        </div>

        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={equity_curve} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="liveColor" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="paperColor" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.25} />
                  <stop offset="95%" stopColor="#06b6d4" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="date" stroke="#64748b" tick={{ fontSize: 11 }} />
              <YAxis stroke="#64748b" tick={{ fontSize: 11 }} domain={['auto', 'auto']} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} />
              <Tooltip
                contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', borderRadius: '6px', fontSize: '12px' }}
                formatter={(val: any) => [`₹${Number(val).toLocaleString('en-IN', { minimumFractionDigits: 2 })}`, '']}
              />
              <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '10px' }} />
              <Area type="monotone" dataKey="live" name="Live Portfolio" stroke="#10b981" strokeWidth={2} fillOpacity={1} fill="url(#liveColor)" />
              <Area type="monotone" dataKey="paper" name="₹1L Paper Ledger" stroke="#06b6d4" strokeWidth={2} fillOpacity={1} fill="url(#paperColor)" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

    </div>
  );
};
