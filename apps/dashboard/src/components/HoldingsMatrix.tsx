import React from 'react';
import { AlertTriangle, ExternalLink, ShieldAlert, CheckCircle2, Layers } from 'lucide-react';
import type { HoldingItem, CorrelationAlert, CorrelationPair, PromoterPledgeItem } from '../types';

interface HoldingsMatrixProps {
  holdings: HoldingItem[];
  breachesDetected: number;
  correlationAlerts: CorrelationAlert[];
  correlationPairs: CorrelationPair[];
  promoterPledges: PromoterPledgeItem[];
}

export const HoldingsMatrix: React.FC<HoldingsMatrixProps> = ({
  holdings = [],
  breachesDetected = 0,
  correlationAlerts = [],
  correlationPairs = [],
  promoterPledges = [],
}) => {
  return (
    <div className="space-y-6">
      
      {/* Alert Banners Strip */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        
        {/* Stop Breach Alert */}
        <div className={`p-4 rounded-lg border text-xs font-mono flex items-start gap-3 ${
          breachesDetected > 0
            ? 'bg-red-950/30 border-red-800/50 text-red-300'
            : 'bg-emerald-950/20 border-emerald-800/40 text-emerald-300'
        }`}>
          {breachesDetected > 0 ? (
            <AlertTriangle className="text-red-400 shrink-0 mt-0.5" size={18} />
          ) : (
            <CheckCircle2 className="text-emerald-400 shrink-0 mt-0.5" size={18} />
          )}
          <div>
            <div className="font-bold uppercase tracking-wider">
              {breachesDetected > 0 ? `${breachesDetected} STOP LOSS BREACH DETECTED` : 'ALL STOPS INTACT'}
            </div>
            <div className="text-[11px] mt-1 text-slate-300 font-sans">
              {breachesDetected > 0
                ? 'Immediate square-off bracket orders staged for market open authorization.'
                : 'Zero portfolio stop losses breached in today’s session.'}
            </div>
          </div>
        </div>

        {/* Correlation Alert */}
        <div className="p-4 rounded-lg border border-amber-800/50 bg-amber-950/30 text-amber-300 text-xs font-mono flex items-start gap-3">
          <Layers className="text-amber-400 shrink-0 mt-0.5" size={18} />
          <div>
            <div className="font-bold uppercase tracking-wider">CORRELATION CLUSTER (&gt;0.75)</div>
            <div className="text-[11px] mt-1 text-slate-300 font-sans">
              {correlationAlerts.length > 0
                ? `${correlationAlerts[0].alert}. Aggregate pair weight capped at 15.0%.`
                : 'Portfolio asset pairwise correlations within safe diversification limits.'}
            </div>
          </div>
        </div>

        {/* Promoter Pledge Alert */}
        <div className="p-4 rounded-lg border border-purple-800/50 bg-purple-950/30 text-purple-300 text-xs font-mono flex items-start gap-3">
          <ShieldAlert className="text-purple-400 shrink-0 mt-0.5" size={18} />
          <div>
            <div className="font-bold uppercase tracking-wider">PROMOTER PLEDGE AUDIT</div>
            <div className="text-[11px] mt-1 text-slate-300 font-sans">
              {promoterPledges.some((p) => p.encumbered_pct > p.threshold_pct)
                ? '1 company exceeds 20.0% promoter share encumbrance ceiling.'
                : 'Zero holdings exceed 20.0% promoter encumbrance ceiling.'}
            </div>
          </div>
        </div>

      </div>

      {/* Holdings & Risk Table */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-white uppercase tracking-wider font-mono">
              Holdings, Concentration &amp; Stop-Loss Matrix
            </h3>
            <p className="text-xs text-slate-400 mt-0.5 font-sans">
              Real-time monitoring of hard stops, single-stock 25% caps, and sector 30% thresholds.
            </p>
          </div>
          <span className="text-xs font-mono text-slate-400">
            Total Holdings: <span className="text-white font-semibold">{holdings.length}</span>
          </span>
        </div>

        <div className="overflow-x-auto rounded border border-slate-800 bg-[#0b1120]">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-900/80 text-slate-400 font-mono text-[11px] uppercase">
                <th className="py-2.5 px-3">Symbol</th>
                <th className="py-2.5 px-3 text-right">Qty</th>
                <th className="py-2.5 px-3 text-right">Avg Price</th>
                <th className="py-2.5 px-3 text-right">Current Price</th>
                <th className="py-2.5 px-3 text-right">Hard Stop</th>
                <th className="py-2.5 px-3 text-right">Weight %</th>
                <th className="py-2.5 px-3 text-right">MTM P&amp;L</th>
                <th className="py-2.5 px-3 text-center">Status</th>
                <th className="py-2.5 px-3 text-center">Audit Grounding</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800 font-mono">
              {holdings.map((h) => {
                const isBreached = h.status === 'STOP_BREACHED';
                const isWeightHigh = h.weight_pct > 25.0;

                return (
                  <tr
                    key={h.symbol}
                    className={`transition-colors ${
                      isBreached ? 'bg-red-950/20 hover:bg-red-900/30' : 'hover:bg-slate-800/40'
                    }`}
                  >
                    <td className="py-2.5 px-3 font-semibold text-white flex items-center gap-2">
                      <span>{h.symbol}</span>
                      <span className="text-[10px] px-1 rounded bg-slate-800 text-slate-400 font-sans">
                        {h.sector}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums">{h.quantity}</td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-slate-300">
                      ₹{h.average_price.toFixed(2)}
                    </td>
                    <td
                      className={`py-2.5 px-3 text-right tabular-nums font-bold ${
                        isBreached ? 'text-red-400' : 'text-slate-100'
                      }`}
                    >
                      ₹{h.current_price.toFixed(2)}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-amber-400 font-medium">
                      ₹{h.hard_stop_price.toFixed(2)}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums">
                      <span className={isWeightHigh ? 'text-amber-400 font-bold' : 'text-slate-300'}>
                        {h.weight_pct.toFixed(2)}%
                      </span>
                      {isWeightHigh && (
                        <span className="ml-1 text-[10px] text-amber-400" title="Exceeds 25% single-stock cap">
                          ⚠
                        </span>
                      )}
                    </td>
                    <td
                      className={`py-2.5 px-3 text-right tabular-nums font-medium ${
                        h.mtm_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'
                      }`}
                    >
                      {h.mtm_pnl >= 0 ? '+' : ''}₹{h.mtm_pnl.toFixed(2)} ({h.pnl_pct >= 0 ? '+' : ''}
                      {h.pnl_pct.toFixed(2)}%)
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      {isBreached ? (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-red-600 text-white tracking-wider animate-pulse inline-block shadow-sm shadow-red-900">
                          STOP BREACHED
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded text-[10px] font-medium bg-emerald-950 text-emerald-400 border border-emerald-800/60 inline-block">
                          HEALTHY
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      {h.source_url ? (
                        <a
                          href={h.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-cyan-400 hover:text-cyan-300 underline text-[11px] font-sans"
                        >
                          <span>NSE Quote</span>
                          <ExternalLink size={11} />
                        </a>
                      ) : (
                        <span className="text-slate-500">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Bottom Grid: Correlation Pairs & Promoter Encumbrance */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        
        {/* Correlation Matrix Card */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-3 font-mono text-xs">
          <div className="flex items-center justify-between">
            <h4 className="font-semibold text-white uppercase tracking-wider">
              Pairwise Correlation Matrix (60-Day)
            </h4>
            <span className="text-slate-400 text-[11px]">Threshold: 0.75</span>
          </div>

          <div className="divide-y divide-slate-800">
            {correlationPairs.map((p) => {
              const exceeds = p.correlation > 0.75;
              return (
                <div key={p.pair} className="py-2.5 flex items-center justify-between">
                  <span className="text-slate-300">{p.pair}</span>
                  <div className="flex items-center gap-2">
                    <span className={`font-bold tabular-nums ${exceeds ? 'text-amber-400' : 'text-slate-200'}`}>
                      r = {p.correlation.toFixed(2)}
                    </span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] ${
                        exceeds
                          ? 'bg-amber-950/80 text-amber-400 border border-amber-800/60'
                          : 'bg-slate-800 text-slate-400'
                      }`}
                    >
                      {exceeds ? 'EXCEEDS CAP' : 'SAFE'}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Promoter Pledge Snapshot Card */}
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-3 font-mono text-xs">
          <div className="flex items-center justify-between">
            <h4 className="font-semibold text-white uppercase tracking-wider">
              Promoter Pledge Audit (BSE / NSE)
            </h4>
            <span className="text-slate-400 text-[11px]">Threshold: 20.0%</span>
          </div>

          <div className="divide-y divide-slate-800">
            {promoterPledges.map((p) => {
              const isAlert = p.encumbered_pct > p.threshold_pct;
              return (
                <div key={p.symbol} className="py-2.5 flex items-center justify-between gap-2">
                  <div>
                    <div className="text-white font-bold">{p.symbol}</div>
                    <div className="text-[10px] text-slate-400 font-sans">
                      Promoter Holding: {p.promoter_holding_pct.toFixed(2)}%
                    </div>
                  </div>
                  <div className="flex items-center gap-2 text-right">
                    <div>
                      <div className={`font-bold tabular-nums ${isAlert ? 'text-red-400' : 'text-emerald-400'}`}>
                        {p.encumbered_pct.toFixed(2)}% Pledged
                      </div>
                      <a
                        href={p.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-[10px] text-cyan-400 underline flex items-center justify-end gap-1 font-sans"
                      >
                        <span>Filing</span>
                        <ExternalLink size={10} />
                      </a>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

      </div>

    </div>
  );
};
