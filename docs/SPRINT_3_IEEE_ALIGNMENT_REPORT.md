# Sprint 3 IEEE Research Paper Alignment Report

**Project:** Federated Smart Blood Bank  
**Date:** 2026-12-20  
**Original Manuscripts (Preserved Unmodified):**
- `Federated_Smart_Blood_Bank_IEEE_Final.docx` (`18,972` bytes, `0` embedded images)
- `Federated_Smart_Blood_Bank_IEEE_Revised.docx` (`31,353` bytes, `0` embedded images)

**New Aligned Manuscript Created:**
- [Federated_Smart_Blood_Bank_IEEE_Sprint3_Aligned.docx](file:///c:/Users/venka/Desktop/smartbloodbank/Federated_Smart_Blood_Bank_IEEE_Sprint3_Aligned.docx) (`1,327,499` bytes, **`6` real embedded 300-DPI PNG figures**, `7` sequential IEEE tables `I–VII`, `15` references preserved verbatim, `83` paragraphs)

**Generator Scripts:**
- [generate_ieee_figures_sprint3.py](file:///c:/Users/venka/Desktop/smartbloodbank/scripts/generate_ieee_figures_sprint3.py)
- [build_ieee_revised_sprint3.py](file:///c:/Users/venka/Desktop/smartbloodbank/scripts/build_ieee_revised_sprint3.py)

---

## 1. Contradiction Reconciliation (Before vs. After)

| Topic | Previous `IEEE_Revised.docx` Claim | Verified Ground Truth (Source / JSON) | Action in `Sprint3_Aligned.docx` |
|---|---|---|---|
| **Dataset size & span** | `82,680` records, `689` days (Jan 2025 – Nov 2026) *(note: default output of `generate_dataset.py` seen in unit tests)* | Processed benchmark powering all checkpoints: **`123,000` records** (`94,920` train `2024-01-31`..`2026-03-31`, `18,360` val `2026-04-01`..`2026-08-31`, `9,720` test `2026-09-01`..`2026-11-20`) per `ml/data/processed/metadata.json`; raw client CSVs `107.11 MB` (`112,309,021` B) | Replaced everywhere with `123,000` synthetic records; **zero** live clinical EHR claims |
| **Feature dimensionality** | Prose said `67` features; Table II summed to `50` (`8+12+6+8+13+3`) | **`62` features** (`39` Z-score scaled continuous + `23` binary/one-hot) per `metadata.json` (`anti_leakage_certified: true`) | Updated Table III to exact `62` features (`9+8+12+6+4+3+20 = 62`) |
| **LSTM architecture** | **`Bi-LSTM`** (5 occurrences, Table III & Fig. 2 ASCII) | **Unidirectional 2-layer LSTM** (`bidirectional=False`, `hidden_dim=64`, MLP `64→32→16→7`, **`68,775` params**, `275,100` B float32) in `ml/models/lstm.py` & `model_config.json` | Corrected everywhere; `Bi-LSTM` mentioned strictly once to disambiguate earlier draft |
| **Library versions** | Hardcoded `PyTorch 2.6`, `XGBoost 2.1` | Runtime read dynamically: Django `5.2.19`, DRF `3.18.3`, PyTorch `2.15.0+cpu`, XGBoost `3.2.0`, Flower `1.44.0`, SHAP `0.51.0`, Opacus `1.6.0`, React `19.3.1` | Populated directly from `importlib.metadata` |
| **FedAvg 7d accuracy** | **`MAE 1.392`**, RMSE `2.581`, WAPE `38.45%` (`"within 2.3%"` of centralized, `5` rounds) | `global_fedavg_lstm.pt` (`10` rounds): **`MAE 1.508`**, RMSE `3.089`, WAPE `41.67%`, R² `0.8302` (`+10.9%` vs centralized LSTM `1.360`) per `phase3_benchmarks.json` & `global_fedavg_lstm_meta.json` | Replaced with verified 10-round checkpoint + 4-round `phase3_experiments.json` (`3/3: 1.519`, `R2 dropout: 1.518`, local-only: `1.756–1.925`) |
| **Communication footprint** | Compared single client payload (`268.65 KB`) vs pooled dataset (`36.9 MB`) | Total 10-round FedAvg bidirectional transfer = **`15.74 MB`** vs `36.90 MB` centralized (`-57.3%`); 4-rd `3/3` = `6.30 MB` (`6,602,400` B) vs `107.11 MB` raw CSVs | Fixed apples-to-apples comparison in Table V & Fig. 6 |
| **XAI methodology** | Cited **`KernelSHAP`** | XGBoost **`shap.TreeExplainer`** (`ml/explainability/shap_explainer.py`) + PyTorch **`IntegratedGradients`** (`32` Riemann steps, `ml/explainability/lstm_explainer.py`); **no `KernelSHAP`** | Updated Section VII & Fig. 5; `KernelSHAP` noted strictly once as removed |
| **Privacy & TLS/mTLS** | Claimed `"TLS 1.3 over HTTPS"` & `"Strict Privacy"`; deferred DP-SGD/SecAgg | Weight-only payload audit verified (`14` tensors, `275,100` B, `0` clinical rows); Flower gRPC **`127.0.0.1:8097` server-auth TLS** only (no mTLS); Opacus DP-SGD **collapsed** (`MAE 3.922`, `R²=0.0064`, single-rd `ε=0.1321`); pairwise `SecAgg` honest-but-curious prototype (`3.97e-8` cancel err); Nginx TLS template static only | Added Table VI + Fig. 6 disclosing exact observed status |
| **HTTP SLA latencies** | Table V listed `184.2 ms`, `89.5 ms`, `34.1 ms`, `412.0 ms`, `12.4 ms` (`"Exceeds SLA"`) | **Unverified** — no HTTP load/SLA benchmark exists | Removed completely; replaced with verified ML/FL timings (`0.15 s` 7d inference, `218.99 s` LSTM train, `328.5 s` GRU train, `4.03 s` XGBoost train) |
| **Automated tests** | `"96 passing test cases"` | **`157/157`** backend tests (`86.03%` unfiltered coverage incl. `settings_prod.py`), **`15/15`** Vitest, **`12/12`** Playwright E2E, `25.47 kB` Vite entry | Updated Abstract, Section VIII (Table VII), and Conclusion |
| **Embedded figures** | **`0` embedded images** (5 text/ASCII `Fig.` placeholders) | **`6` real 300-DPI PNG figures** embedded sequentially (`Fig. 1` → `Fig. 6`) | Visually inspected & verified `embedded_images=6` via `python-docx` |

---

## 2. Embedded Figures Inventory (`docs/ieee_figures/`)

| Figure | File | Size (Bytes) | Data Source / Visual Check |
|---|---|---:|---|
| Fig. 1 | `fig1_system_architecture.png` | `297,439` | Four-plane implemented architecture (`54` PG tables verified; `*` static container disclaimer) |
| Fig. 2 | `fig2_federated_workflow.png` | `232,298` | Flower `1.44.0` FedAvg workflow + payload auditor (re-routed bottom broadcast arrow — zero overlap verified visually) |
| Fig. 3 | `fig3_ml_benchmarking.png` | `198,675` | `ml/evaluation/phase3_benchmarks.json` (7d direct, 14d/30d rollout MAE & WAPE) |
| Fig. 4 | `fig4_forecasting_results.png` | `265,447` | `phase3_benchmarks.json` (D1–D7 per-step) + `phase5_multiseed_validation.json` (30d weekly drift) |
| Fig. 5 | `fig5_shap_feature_importance.png` | `209,836` | Direct copy of `ml/explainability/plots/shap_global_bar.png` (Day 1 XGBoost TreeExplainer top 15) |
| Fig. 6 | `fig6_privacy_communication.png` | `202,568` | `centralized_vs_federated.json` (`36.90` vs `15.74 MB`) + `phase5_privacy_results.json` (DP-SGD `3.922`, `R²=0.0064`; arrow overlap fixed & verified visually) |

---

## 3. Automated Programmatic Self-Audit Output

Executed automatically by `scripts/build_ieee_revised_sprint3.py` (exit `0`):
- `embedded_images=6`, `paragraphs=83`, `tables=7`, `references=15`
- Forbidden stale claims: `'82,680': 0`, `'689': 0`, `'184.2 ms': 0`, `'89.5 ms': 0`, `'34.1 ms': 0`, `'412.0 ms': 0`, `'12.4 ms': 0`, `'96 passing': 0`, `'TLS 1.3': 0`
- Explicit correction disclosures (1 mention each): `'Bi-LSTM': 1`, `'KernelSHAP': 1`, `'1.392': 1`, `'67-feature': 1`, `'2.3%': 1`

> **Scholarly Note on References:** References `[1]`–`[15]` were preserved verbatim from `Federated_Smart_Blood_Bank_IEEE_Revised.docx`. Before formal IEEE journal submission, verify all DOIs (especially `[8]`–`[10]`, dated 2025–2026) and add author names/affiliations/ORCID metadata. Also note `generate_dataset.py` default script parameters vs. `ml/data/processed/metadata.json` (`123,000` rows, `62` features) should be reconciled if regenerating synthetic data from scratch.
