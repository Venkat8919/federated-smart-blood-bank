import { useState, useEffect } from 'react'

export default function App() {
  const [apiStatus, setApiStatus] = useState({ checked: false, online: false, message: 'Checking backend...' })

  useEffect(() => {
    const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'
    fetch(`${apiBase}/health/`)
      .then((res) => res.json())
      .then((data) => {
        setApiStatus({ checked: true, online: true, message: data.message || 'Django API Online' })
      })
      .catch(() => {
        setApiStatus({ checked: true, online: false, message: 'Backend currently offline (start Django to connect)' })
      })
  }, [])

  const modules = [
    { id: 1, name: 'Authentication & RBAC', app: 'backend/users', status: 'Initialized' },
    { id: 2, name: 'Hospitals & Blood Banks', app: 'backend/hospitals', status: 'Initialized' },
    { id: 3, name: 'Donor Management', app: 'backend/donors', status: 'Initialized' },
    { id: 4, name: 'Blood Donations & Screening', app: 'backend/donations', status: 'Initialized' },
    { id: 5, name: 'Blood Inventory & Components', app: 'backend/inventory', status: 'Initialized' },
    { id: 6, name: 'Blood Requests & Tracking', app: 'backend/blood_requests', status: 'Initialized' },
    { id: 7, name: 'Demand Prediction (PyTorch)', app: 'ml/models (LSTM/GRU/XGB)', status: 'Initialized' },
    { id: 8, name: 'Federated Learning (Flower)', app: 'federated/ (FedAvg)', status: 'Initialized' },
    { id: 9, name: 'SHAP Explainability Engine', app: 'ml/explainability', status: 'Initialized' },
    { id: 10, name: 'Shortage & Expiry Alerts', app: 'backend/notifications', status: 'Initialized' },
    { id: 11, name: 'Inter-Bank Sharing & TFI DSS', app: 'backend/blood_transfers', status: 'Initialized' },
    { id: 12, name: 'Analytics Dashboards', app: 'backend/analytics', status: 'Initialized' },
  ]

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 p-6 md:p-12">
      <div className="max-w-6xl mx-auto space-y-8">
        {/* Header */}
        <header className="border-b border-slate-800 pb-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div>
            <div className="flex items-center gap-3">
              <span className="inline-block w-4 h-4 rounded-full bg-red-600 animate-pulse"></span>
              <h1 className="text-2xl md:text-3xl font-bold tracking-tight text-white">
                Federated Smart Blood Bank
              </h1>
            </div>
            <p className="text-sm text-slate-400 mt-1">
              Distributed Blood Management, Federated Demand Forecasting (Flower/FedAvg), & Inter-Bank Sharing DSS
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span
              className={`px-3 py-1 text-xs font-semibold rounded-full border ${
                apiStatus.online
                  ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                  : 'bg-amber-500/10 text-amber-400 border-amber-500/30'
              }`}
            >
              {apiStatus.message}
            </span>
          </div>
        </header>

        {/* Overview Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="p-5 rounded-xl bg-slate-800/60 border border-slate-700/60">
            <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold">Backend Engine</div>
            <div className="text-xl font-bold text-white mt-1">Django 5 + DRF</div>
            <div className="text-xs text-slate-400 mt-2">REST API & PostgreSQL</div>
          </div>
          <div className="p-5 rounded-xl bg-slate-800/60 border border-slate-700/60">
            <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold">Frontend SPA</div>
            <div className="text-xl font-bold text-white mt-1">React 18 + Vite</div>
            <div className="text-xs text-slate-400 mt-2">Tailwind CSS UI</div>
          </div>
          <div className="p-5 rounded-xl bg-slate-800/60 border border-slate-700/60">
            <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold">Demand Forecasting</div>
            <div className="text-xl font-bold text-white mt-1">PyTorch LSTM</div>
            <div className="text-xs text-slate-400 mt-2">GRU, XGBoost & SHAP</div>
          </div>
          <div className="p-5 rounded-xl bg-slate-800/60 border border-slate-700/60">
            <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold">Federated Mesh</div>
            <div className="text-xl font-bold text-white mt-1">Flower (FedAvg)</div>
            <div className="text-xs text-slate-400 mt-2">Privacy-Preserving Consensus</div>
          </div>
        </div>

        {/* Core Modules Matrix */}
        <section className="bg-slate-800/40 border border-slate-700/60 rounded-xl p-6">
          <div className="flex justify-between items-center mb-4">
            <h2 className="text-lg font-semibold text-white">System Architecture & Core Modules</h2>
            <span className="text-xs text-slate-400">12 / 12 Initialized</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {modules.map((m) => (
              <div
                key={m.id}
                className="p-3.5 rounded-lg bg-slate-800/80 border border-slate-700/40 hover:border-slate-600 transition"
              >
                <div className="flex justify-between items-start">
                  <span className="text-xs font-mono text-slate-400">0{m.id}.</span>
                  <span className="text-[11px] px-2 py-0.5 rounded bg-sky-500/10 text-sky-400 font-medium">
                    {m.status}
                  </span>
                </div>
                <div className="font-medium text-sm text-slate-200 mt-1">{m.name}</div>
                <div className="text-xs font-mono text-slate-400 mt-1 truncate">{m.app}</div>
              </div>
            ))}
          </div>
        </section>

        {/* Footer info */}
        <footer className="text-center text-xs text-slate-400 pt-4">
          Federated Smart Blood Bank &bull; Final-Year Engineering Architecture Initialization &bull; Safe Clinical DSS
        </footer>
      </div>
    </div>
  )
}
