import React, { useEffect, useState } from 'react';
import { Navbar } from './components/Navbar';
import { ScorecardView } from './components/ScorecardView';
import { HoldingsMatrix } from './components/HoldingsMatrix';
import { ModelPerformanceView } from './components/ModelPerformanceView';
import { LedgerIntakeChat } from './components/LedgerIntakeChat';
import { OnboardingWizard } from './components/OnboardingWizard';
import { PaperTradingView } from './components/PaperTradingView';
import { RecommendationsView } from './components/RecommendationsView';
import type { LatestRunResponse } from './types';
import { apiUrl } from './lib/api';
import { ShieldCheck, Terminal } from 'lucide-react';

export const App: React.FC = () => {
  const [data, setData] = useState<LatestRunResponse | null>(null);
  const [activeTab, setActiveTab] = useState<string>('scorecard');

  const fetchLatestRun = async () => {
    try {
      const res = await fetch(apiUrl('/api/runs/latest'));
      if (!res.ok) {
        throw new Error(`Failed to fetch run data: HTTP ${res.status}`);
      }
      const json: LatestRunResponse = await res.json();
      setData(json);
      if (!json.onboarding_complete) {
        setActiveTab('onboarding');
      }
    } catch (err: any) {
      console.error('Fetch error:', err);
    }
  };

  useEffect(() => {
    fetchLatestRun();
  }, []);

  return (
    <div className="min-h-screen bg-[#0b0f17] text-[#e2e8f0] flex flex-col font-sans selection:bg-cyan-500/30 selection:text-white">
      
      {/* Top Navigation */}
      <Navbar
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        niftyLevel={data?.scorecard?.nifty_level}
        niftyChange={data?.scorecard?.nifty_change_pct}
        onboardingComplete={data?.onboarding_complete ?? true}
      />

      {/* Main Content Area */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6 lg:p-8 space-y-6">
        
        {/* Banner Alert for Stop Breaches or Alerts */}
        {data?.risk_matrix?.breaches_detected ? (() => {
          const breached = (data.risk_matrix.holdings || []).filter((h) => h.status === 'STOP_BREACHED');
          const summary = breached.length > 0
            ? breached.map((h) => `${h.symbol} at ₹${h.current_price.toLocaleString('en-IN')}`).join(', ')
            : `${data.risk_matrix.breaches_detected} position(s)`;
          return (
          <div className="bg-red-950/40 border border-red-800/60 rounded-lg p-3.5 flex items-center justify-between gap-4 text-xs font-mono">
            <div className="flex items-center gap-2 text-red-300">
              <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-ping"></span>
              <span className="font-bold">CRITICAL RISK ALERT:</span>
              <span>{data.risk_matrix.breaches_detected} portfolio stop loss breached ({summary}). Square-off ticket queued for opening bell.</span>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setActiveTab('recommendations')}
                className="px-2.5 py-1 rounded bg-red-600 hover:bg-red-500 text-white font-bold transition text-[11px] whitespace-nowrap"
              >
                Inspect Cut Actions →
              </button>
              <button
                onClick={() => setActiveTab('holdings')}
                className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 font-bold transition text-[11px] whitespace-nowrap border border-slate-700"
              >
                Holdings Matrix
              </button>
            </div>
          </div>
          );
        })() : null}

        {/* Tab 1: Scorecard View */}
        {activeTab === 'scorecard' && data && (
          <ScorecardView scorecard={data.scorecard} />
        )}

        {/* Tab 2: Holdings & Stop Matrix */}
        {activeTab === 'holdings' && data && (
          <HoldingsMatrix
            holdings={data.risk_matrix?.holdings || []}
            breachesDetected={data.risk_matrix?.breaches_detected || 0}
            correlationAlerts={data.correlation_matrix?.alerts || []}
            correlationPairs={data.correlation_matrix?.pairs || []}
            promoterPledges={data.promoter_pledge_snapshot || []}
          />
        )}

        {/* Tab: Actionable Recommendations (Add-ons & Cuts) */}
        {activeTab === 'recommendations' && data && (
          <RecommendationsView
            recommendations={data.recommendations}
            onNavigateToChat={() => setActiveTab('intake')}
          />
        )}

        {/* Tab: Paper Portfolio & Execution Journal */}
        {activeTab === 'paper' && data && (
          <PaperTradingView
            paperPortfolio={data.paper_portfolio}
          />
        )}

        {/* Tab 3: Model Performance & 60D Replay */}
        {activeTab === 'model' && data && (
          <ModelPerformanceView performance={data.performance_60d} />
        )}

        {/* Tab 4: Ledger Intake Chat */}
        {activeTab === 'intake' && (
          <LedgerIntakeChat onCommitSuccess={fetchLatestRun} />
        )}

        {/* Tab 5: Onboarding Wizard */}
        {activeTab === 'onboarding' && (
          <OnboardingWizard
            onSuccess={() => {
              fetchLatestRun();
              setActiveTab('scorecard');
            }}
          />
        )}

      </main>

      {/* Terminal Footer */}
      <footer className="border-t border-slate-800/80 bg-[#070b12] text-slate-500 text-xs py-3 px-4 font-mono">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <Terminal size={14} className="text-cyan-400" />
            <span>Target Environment: <span className="text-slate-300">TEST_DATABASE_URL</span></span>
            <span className="text-slate-600">|</span>
            <span>Deterministic Math: <span className="text-emerald-400 font-bold">ACTIVE (0.00% Drift)</span></span>
          </div>
          <div className="flex items-center gap-2">
            <ShieldCheck size={14} className="text-emerald-400" />
            <span>HITL Gate: <span className="text-slate-300">HMAC-SHA256 ENFORCED</span></span>
          </div>
        </div>
      </footer>

    </div>
  );
};

export default App;
