import React, { useState } from 'react';
import Papa from 'papaparse';
import { UploadCloud, CheckCircle, Plus, Trash2, ArrowRight } from 'lucide-react';
import { apiUrl } from '../lib/api';

interface OnboardingWizardProps {
  onSuccess: () => void;
}

export const OnboardingWizard: React.FC<OnboardingWizardProps> = ({ onSuccess }) => {
  const [mode, setMode] = useState<'csv' | 'grid' | 'natural'>('csv');
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvPreview, setCsvPreview] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [importResult, setImportResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  // Editable Grid State (starts empty; populated by user onboarding)
  const [gridHoldings, setGridHoldings] = useState([
    { symbol: '', quantity: 0, average_price: 0, current_price: 0, hard_stop_price: 0, sector: 'GENERAL' },
  ]);
  const [liquidCash, setLiquidCash] = useState(0.0);
  const [paperCash, setPaperCash] = useState(100000.0);

  // Natural language setup
  const [nlText, setNlText] = useState('');

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setCsvFile(file);
    setError(null);

    Papa.parse(file, {
      header: true,
      skipEmptyLines: true,
      complete: (results) => {
        setCsvPreview(results.data.slice(0, 5));
      },
      error: (err) => {
        setError(`CSV parse error: ${err.message}`);
      },
    });
  };

  const handleImportSubmit = async () => {
    setLoading(true);
    setError(null);
    setImportResult(null);

    try {
      let res;
      if (mode === 'csv') {
        if (!csvFile) {
          throw new Error('Please select a CSV file to upload.');
        }
        const formData = new FormData();
        formData.append('file', csvFile);
        res = await fetch(apiUrl('/api/onboarding/import'), {
          method: 'POST',
          body: formData,
        });
      } else if (mode === 'natural') {
        if (!nlText.trim()) {
          throw new Error('Please enter your Day-0 portfolio setup in natural language.');
        }
        const payload = {
          natural_language: nlText.trim(),
          paper_cash: { available_cash: paperCash },
        };
        res = await fetch(apiUrl('/api/onboarding/import'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
      } else {
        // Send structured payload (filter out blank rows)
        const cleanHoldings = gridHoldings.filter((h) => h.symbol.trim().length > 0 && h.quantity > 0);
        const payload = {
          holdings: cleanHoldings,
          cash: { liquid_cash: liquidCash, stcg_tax_reserve: 0.0 },
          paper_cash: { available_cash: paperCash },
          watchlist: [],
          rules: [],
        };
        res = await fetch(apiUrl('/api/onboarding/import'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
      }

      if (!res.ok) {
        const errJson = await res.json();
        throw new Error(errJson.detail || 'Import failed');
      }

      const result = await res.json();
      setImportResult(result);
      onSuccess();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const addGridRow = () => {
    setGridHoldings([
      ...gridHoldings,
      { symbol: '', quantity: 0, average_price: 0, current_price: 0, hard_stop_price: 0, sector: 'GENERAL' },
    ]);
  };

  const removeGridRow = (index: number) => {
    setGridHoldings(gridHoldings.filter((_, i) => i !== index));
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      
      {/* Onboarding Header */}
      <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-2">
        <div className="flex items-center gap-2">
          <UploadCloud className="text-cyan-400" size={22} />
          <h2 className="text-base font-bold text-white font-mono uppercase tracking-wider">
            Day-0 Portfolio Onboarding Wizard
          </h2>
        </div>
        <p className="text-xs text-slate-400 font-sans">
          Initialize production holdings, GTT bracket orders, liquid cash, and ₹1,00,000 paper baseline.
          Supports Zerodha/Groww CSV export, interactive editable grid, or natural language intake.
        </p>

        {/* Tab Selector */}
        <div className="pt-3 flex items-center gap-2 border-t border-slate-800">
          <button
            onClick={() => setMode('csv')}
            className={`px-3 py-1.5 rounded text-xs font-mono transition ${
              mode === 'csv'
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                : 'text-slate-400 hover:text-white bg-slate-800/40'
            }`}
          >
            Zerodha / Groww CSV Upload
          </button>
          <button
            onClick={() => setMode('grid')}
            className={`px-3 py-1.5 rounded text-xs font-mono transition ${
              mode === 'grid'
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                : 'text-slate-400 hover:text-white bg-slate-800/40'
            }`}
          >
            Interactive Editable Grid
          </button>
          <button
            onClick={() => setMode('natural')}
            className={`px-3 py-1.5 rounded text-xs font-mono transition ${
              mode === 'natural'
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                : 'text-slate-400 hover:text-white bg-slate-800/40'
            }`}
          >
            Natural Language Setup
          </button>
        </div>
      </div>

      {/* Mode 1: CSV Upload */}
      {mode === 'csv' && (
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-4">
          <div className="border-2 border-dashed border-slate-700 hover:border-cyan-500/60 rounded-lg p-8 text-center transition">
            <input
              type="file"
              accept=".csv"
              onChange={handleFileChange}
              id="csv-upload"
              className="hidden"
            />
            <label htmlFor="csv-upload" className="cursor-pointer space-y-2 flex flex-col items-center">
              <UploadCloud size={32} className="text-cyan-400" />
              <div className="text-xs font-medium text-white">
                {csvFile ? csvFile.name : 'Click to select Zerodha or Groww holdings CSV'}
              </div>
              <div className="text-[11px] text-slate-500">
                Supports Standard Zerodha Console &amp; Groww Reports CSV formats
              </div>
            </label>
          </div>

          {/* CSV Preview */}
          {csvPreview.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-mono text-slate-300 uppercase">CSV Parsed Preview (Top 5 rows):</div>
              <div className="overflow-x-auto rounded border border-slate-800 bg-[#0b1120]">
                <table className="w-full text-left text-xs font-mono border-collapse">
                  <thead>
                    <tr className="border-b border-slate-800 bg-slate-900 text-slate-400">
                      {Object.keys(csvPreview[0] || {}).map((k) => (
                        <th key={k} className="py-2 px-3">{k}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800 text-slate-300">
                    {csvPreview.map((row, idx) => (
                      <tr key={idx}>
                        {Object.values(row).map((val: any, i) => (
                          <td key={i} className="py-1.5 px-3">{String(val)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Mode 2: Editable Grid */}
      {mode === 'grid' && (
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono text-white uppercase font-bold">Holdings &amp; Stop Specifications</span>
            <button
              onClick={addGridRow}
              className="flex items-center gap-1 text-xs font-mono text-cyan-400 hover:text-cyan-300 bg-cyan-950/60 border border-cyan-800/60 px-2.5 py-1 rounded"
            >
              <Plus size={14} />
              <span>Add Stock</span>
            </button>
          </div>

          <div className="overflow-x-auto rounded border border-slate-800 bg-[#0b1120]">
            <table className="w-full text-left text-xs font-mono border-collapse">
              <thead>
                <tr className="border-b border-slate-800 bg-slate-900 text-slate-400 uppercase text-[11px]">
                  <th className="py-2 px-2.5">Symbol</th>
                  <th className="py-2 px-2.5">Sector</th>
                  <th className="py-2 px-2.5 text-right">Qty</th>
                  <th className="py-2 px-2.5 text-right">Avg Price</th>
                  <th className="py-2 px-2.5 text-right">Current Price</th>
                  <th className="py-2 px-2.5 text-right">Hard Stop</th>
                  <th className="py-2 px-2.5 text-center">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {gridHoldings.map((h, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/30">
                    <td className="py-1.5 px-2">
                      <input
                        type="text"
                        value={h.symbol}
                        onChange={(e) => {
                          const updated = [...gridHoldings];
                          updated[idx].symbol = e.target.value.toUpperCase();
                          setGridHoldings(updated);
                        }}
                        className="bg-[#131d31] border border-slate-800 rounded px-2 py-1 text-white w-24 font-bold"
                      />
                    </td>
                    <td className="py-1.5 px-2">
                      <input
                        type="text"
                        value={h.sector}
                        onChange={(e) => {
                          const updated = [...gridHoldings];
                          updated[idx].sector = e.target.value;
                          setGridHoldings(updated);
                        }}
                        className="bg-[#131d31] border border-slate-800 rounded px-2 py-1 text-slate-300 w-24"
                      />
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <input
                        type="number"
                        value={h.quantity}
                        onChange={(e) => {
                          const updated = [...gridHoldings];
                          updated[idx].quantity = Number(e.target.value);
                          setGridHoldings(updated);
                        }}
                        className="bg-[#131d31] border border-slate-800 rounded px-2 py-1 text-white text-right w-16"
                      />
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <input
                        type="number"
                        value={h.average_price}
                        onChange={(e) => {
                          const updated = [...gridHoldings];
                          updated[idx].average_price = Number(e.target.value);
                          setGridHoldings(updated);
                        }}
                        className="bg-[#131d31] border border-slate-800 rounded px-2 py-1 text-white text-right w-24"
                      />
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <input
                        type="number"
                        value={h.current_price}
                        onChange={(e) => {
                          const updated = [...gridHoldings];
                          updated[idx].current_price = Number(e.target.value);
                          setGridHoldings(updated);
                        }}
                        className="bg-[#131d31] border border-slate-800 rounded px-2 py-1 text-white text-right w-24"
                      />
                    </td>
                    <td className="py-1.5 px-2 text-right">
                      <input
                        type="number"
                        value={h.hard_stop_price}
                        onChange={(e) => {
                          const updated = [...gridHoldings];
                          updated[idx].hard_stop_price = Number(e.target.value);
                          setGridHoldings(updated);
                        }}
                        className="bg-[#131d31] border border-slate-800 rounded px-2 py-1 text-amber-400 text-right w-24 font-bold"
                      />
                    </td>
                    <td className="py-1.5 px-2 text-center">
                      <button
                        onClick={() => removeGridRow(idx)}
                        className="text-slate-500 hover:text-red-400 p-1"
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Cash Reserves */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 font-mono text-xs">
            <div>
              <label className="text-slate-400 block mb-1">Liquid Cash Balance (₹)</label>
              <input
                type="number"
                value={liquidCash}
                onChange={(e) => setLiquidCash(Number(e.target.value))}
                className="bg-[#131d31] border border-slate-800 rounded px-3 py-1.5 text-white w-full"
              />
            </div>
            <div>
              <label className="text-slate-400 block mb-1">Paper Benchmark Starting Capital (₹)</label>
              <input
                type="number"
                value={paperCash}
                onChange={(e) => setPaperCash(Number(e.target.value))}
                className="bg-[#131d31] border border-slate-800 rounded px-3 py-1.5 text-white w-full"
              />
            </div>
          </div>
        </div>
      )}

      {/* Mode 3: Natural Language Setup */}
      {mode === 'natural' && (
        <div className="bg-[#0f172a] border border-slate-800 rounded-lg p-5 shadow-sm space-y-3 font-mono text-xs">
          <label className="text-white block font-bold uppercase">
            Describe Day-0 Portfolio Setup in Natural Language
          </label>
          <textarea
            rows={4}
            value={nlText}
            onChange={(e) => setNlText(e.target.value)}
            placeholder="Example: I hold 10 INFY at 1500 with 1450 stop, 5 TCS at 3700 with 3550 stop, and ₹25,000 cash."
            className="w-full bg-[#131d31] border border-slate-800 rounded-lg p-3 text-slate-200 focus:outline-none focus:border-cyan-500 text-xs"
          />
          <div className="text-[11px] text-slate-400 font-sans">
            The platform will parse tickers, quantities, average prices, and stops deterministically.
          </div>
        </div>
      )}

      {/* Submit Button */}
      <div className="flex items-center justify-between">
        <div className="text-xs text-slate-400 font-mono">
          Target Schema: <code className="text-cyan-400">PostgreSQL Ledger (Live)</code>
        </div>
        <button
          onClick={handleImportSubmit}
          disabled={loading}
          className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-mono font-bold px-6 py-2.5 rounded-lg transition shadow-lg shadow-emerald-950 flex items-center gap-2"
        >
          {loading ? (
            <span>Importing...</span>
          ) : (
            <>
              <span>Complete Day-0 Onboarding</span>
              <ArrowRight size={14} />
            </>
          )}
        </button>
      </div>

      {/* Feedback Messages */}
      {error && (
        <div className="p-3 rounded bg-red-950/80 border border-red-800 text-red-300 text-xs font-mono">
          Import Error: {error}
        </div>
      )}

      {importResult && (
        <div className="p-4 rounded bg-emerald-950/80 border border-emerald-800 text-emerald-300 text-xs font-mono space-y-1">
          <div className="font-bold flex items-center gap-1.5">
            <CheckCircle size={16} className="text-emerald-400" />
            <span>Onboarding Imported Successfully!</span>
          </div>
          <div>Holdings Imported: {importResult.holdings_count} | Status: {importResult.status}</div>
        </div>
      )}

    </div>
  );
};
