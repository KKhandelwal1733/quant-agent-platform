import React from 'react';
import { Award, Clock, ArrowDownRight, ArrowUpRight, ShieldCheck, History } from 'lucide-react';
import type { PaperPortfolioData } from '../types';

interface PaperTradingViewProps {
  paperPortfolio?: PaperPortfolioData;
}

export const PaperTradingView: React.FC<PaperTradingViewProps> = ({ paperPortfolio }) => {
  const {
    available_cash = 104500.0,
    starting_capital = 100000.0,
    total_valuation = 124650.0,
    holdings = [],
    past_orders = [],
  } = paperPortfolio || {};

  const totalReturnPct = ((total_valuation - starting_capital) / starting_capital) * 100.0;

  return (
    <div className="space-y-6">
      
      {/* Top Paper Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-4 font-mono">
          <div className="flex items-center justify-between text-slate-400 text-xs">
            <span>TOTAL PAPER VALUATION</span>
            <Award size={16} className="text-cyan-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="text-2xl font-bold text-white tabular-nums">
              ₹{total_valuation.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
            </span>
            <span className="text-xs text-cyan-400 font-bold tabular-nums">
              +{totalReturnPct.toFixed(2)}%
            </span>
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            Initial Capital: ₹{starting_capital.toLocaleString('en-IN')}
          </div>
        </div>

        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-4 font-mono">
          <div className="flex items-center justify-between text-slate-400 text-xs">
            <span>AVAILABLE PAPER CASH</span>
            <ShieldCheck size={16} className="text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-emerald-400 tabular-nums">
            ₹{available_cash.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
          </div>
          <div className="mt-1 text-[11px] text-slate-400">
            Unallocated capital for new setups
          </div>
        </div>

        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-4 font-mono">
          <div className="flex items-center justify-between text-slate-400 text-xs">
            <span>LOOK-AHEAD BIAS ENFORCEMENT</span>
            <Clock size={16} className="text-amber-400" />
          </div>
          <div className="mt-2 text-xs text-slate-200">
            <span className="text-cyan-400 font-bold">FILLED_AT_CLOSE:</span> Pre-close signals<br />
            <span className="text-amber-400 font-bold">QUEUED_NEXT_OPEN:</span> Next session open
          </div>
          <div className="mt-1 text-[10px] text-slate-400">
            Zero look-ahead price matching guarantee
          </div>
        </div>

      </div>

      {/* 1. Paper Holdings Table */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-white uppercase tracking-wider font-mono">
              Current Paper Holdings
            </h3>
            <p className="text-xs text-slate-400 mt-0.5 font-sans">
              Autonomous ₹1L benchmark positions executed by daily audit signals.
            </p>
          </div>
          <span className="text-xs font-mono text-slate-400">
            Active Holdings: <span className="text-white font-bold">{holdings.length}</span>
          </span>
        </div>

        <div className="overflow-x-auto rounded border border-slate-800 bg-[#0b1120]">
          <table className="w-full text-left text-xs font-mono border-collapse">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-900/80 text-slate-400 text-[11px] uppercase">
                <th className="py-2.5 px-3">Symbol</th>
                <th className="py-2.5 px-3 text-right">Qty</th>
                <th className="py-2.5 px-3 text-right">Avg Price</th>
                <th className="py-2.5 px-3 text-right">Current Price</th>
                <th className="py-2.5 px-3 text-right">Hard Stop</th>
                <th className="py-2.5 px-3 text-right">Target</th>
                <th className="py-2.5 px-3 text-right">MTM P&amp;L</th>
                <th className="py-2.5 px-3 text-center">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {holdings.map((h) => (
                <tr key={h.symbol} className="hover:bg-slate-800/40 transition">
                  <td className="py-2.5 px-3 font-semibold text-white flex items-center gap-2">
                    <span>{h.symbol}</span>
                    <span className="text-[10px] px-1 rounded bg-slate-800 text-slate-400 font-sans">
                      {h.sector}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 text-right tabular-nums">{h.quantity}</td>
                  <td className="py-2.5 px-3 text-right tabular-nums text-slate-300">₹{h.average_price.toFixed(2)}</td>
                  <td className="py-2.5 px-3 text-right tabular-nums text-white font-bold">₹{h.current_price.toFixed(2)}</td>
                  <td className="py-2.5 px-3 text-right tabular-nums text-amber-400">₹{h.hard_stop_price.toFixed(2)}</td>
                  <td className="py-2.5 px-3 text-right tabular-nums text-cyan-400">{h.target_price ? `₹${h.target_price.toFixed(2)}` : '—'}</td>
                  <td className={`py-2.5 px-3 text-right tabular-nums font-bold ${h.mtm_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {h.mtm_pnl >= 0 ? '+' : ''}₹{h.mtm_pnl.toFixed(2)} ({h.pnl_pct >= 0 ? '+' : ''}{h.pnl_pct.toFixed(2)}%)
                  </td>
                  <td className="py-2.5 px-3 text-center">
                    <span className="px-2 py-0.5 rounded text-[10px] bg-emerald-950 text-emerald-400 border border-emerald-800/60 font-sans">
                      {h.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* 2. Past Paper Orders & Execution Journal */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <History size={16} className="text-cyan-400" />
            <h3 className="text-sm font-semibold text-white uppercase tracking-wider font-mono">
              Paper Order Execution Journal (Past Trades)
            </h3>
          </div>
          <span className="text-xs font-mono text-slate-400">
            Total Orders: <span className="text-white font-bold">{past_orders.length}</span>
          </span>
        </div>

        <div className="overflow-x-auto rounded border border-slate-800 bg-[#0b1120]">
          <table className="w-full text-left text-xs font-mono border-collapse">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-900/80 text-slate-400 text-[11px] uppercase">
                <th className="py-2.5 px-3">Order ID</th>
                <th className="py-2.5 px-3">Date / Time</th>
                <th className="py-2.5 px-3">Symbol</th>
                <th className="py-2.5 px-3 text-center">Side</th>
                <th className="py-2.5 px-3 text-right">Qty</th>
                <th className="py-2.5 px-3 text-right">Order Price</th>
                <th className="py-2.5 px-3 text-right">SL / Target</th>
                <th className="py-2.5 px-3 text-center">Timing Status</th>
                <th className="py-2.5 px-3">Execution Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800 text-slate-300">
              {past_orders.map((o) => {
                const isBuy = o.side === 'BUY';
                const isFilled = o.order_timing_status === 'FILLED_AT_CLOSE';

                return (
                  <tr key={o.paper_order_id} className="hover:bg-slate-800/40 transition">
                    <td className="py-2.5 px-3 text-cyan-400 font-bold">{o.paper_order_id}</td>
                    <td className="py-2.5 px-3 text-slate-400 text-[11px]">{o.date}</td>
                    <td className="py-2.5 px-3 text-white font-semibold">{o.symbol}</td>
                    <td className="py-2.5 px-3 text-center">
                      <span className={`inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-bold ${
                        isBuy ? 'bg-emerald-950 text-emerald-400 border border-emerald-800' : 'bg-red-950 text-red-400 border border-red-800'
                      }`}>
                        {isBuy ? <ArrowUpRight size={10} /> : <ArrowDownRight size={10} />}
                        {o.side}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums">{o.quantity}</td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-white">₹{o.price.toFixed(2)}</td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-slate-400 text-[11px]">
                      SL ₹{o.stop_loss.toFixed(0)} | TGT ₹{o.target_price.toFixed(0)}
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        isFilled
                          ? 'bg-emerald-950/80 text-emerald-300 border border-emerald-800/80'
                          : 'bg-amber-950/80 text-amber-300 border border-amber-800/80'
                      }`}>
                        {o.order_timing_status}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-400 text-[11px] font-sans">
                      {o.notes || 'Executed in session.'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

    </div>
  );
};
