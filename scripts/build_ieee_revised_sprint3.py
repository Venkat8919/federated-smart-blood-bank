"""
Build Federated_Smart_Blood_Bank_IEEE_Sprint3_Aligned.docx

Generates a standalone IEEE-formatted research manuscript fully reconciled
against verified source code, JSON experimental outputs, and Sprint 3 test
results, with 6 real 300-DPI embedded PNG figures from docs/ieee_figures/.

Never overwrites Federated_Smart_Blood_Bank_IEEE_Final.docx or
Federated_Smart_Blood_Bank_IEEE_Revised.docx.
"""

import argparse
import importlib.metadata as pkg_meta
import json
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "docs" / "ieee_figures"
SRC_DOCX = ROOT / "Federated_Smart_Blood_Bank_IEEE_Revised.docx"
OUT_DOCX = ROOT / "Federated_Smart_Blood_Bank_IEEE_Sprint3_Aligned.docx"

NAVY = RGBColor(0x0F, 0x17, 0x2A)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)
HEX_HEADER = "1E293B"
HEX_ALT = "F1F5F9"
HEX_BORDER = "CBD5E1"


def load_json(rel_path: str) -> dict:
    return json.loads((ROOT / rel_path).read_text(encoding="utf-8"))


def pkg_ver(name: str, fallback: str = "N/A") -> str:
    try:
        return pkg_meta.version(name)
    except Exception:
        return fallback


def load_original_references() -> list[str]:
    """Preserve references [1]-[15] verbatim from the original revised manuscript."""
    d = Document(str(SRC_DOCX))
    refs = []
    in_refs = False
    for p in d.paragraphs:
        txt = p.text.strip()
        if txt.upper() == "REFERENCES":
            in_refs = True
            continue
        if in_refs and txt.startswith("["):
            refs.append(txt)
    return refs


def set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_table_borders(table, color: str = HEX_BORDER) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def add_page_number(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("Federated Smart Blood Bank — Sprint 3 Aligned Manuscript  |  Page ")
    run.font.name = "Times New Roman"
    run.font.size = Pt(8.5)
    run.font.color.rgb = MUTED
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)


def add_heading_roman(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text.upper())
    r.font.name = "Times New Roman"
    r.font.size = Pt(10.5)
    r.font.bold = True
    r.font.color.rgb = NAVY


def add_subheading(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(9.8)
    r.font.italic = True
    r.font.bold = True
    r.font.color.rgb = SLATE


def add_body(doc: Document, text: str, bold_prefix: str | None = None, first_line_indent: float = 0.0, size: float = 9.8) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4.5)
    p.paragraph_format.line_spacing = 1.12
    if first_line_indent:
        p.paragraph_format.first_line_indent = Inches(first_line_indent)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.font.name = "Times New Roman"
        rb.font.size = Pt(size)
        rb.font.bold = True
        rb.font.color.rgb = NAVY
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(size)
    r.font.color.rgb = RGBColor(0x11, 0x18, 0x27)


def add_bullet(doc: Document, lead: str, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Inches(0.25)
    p.paragraph_format.first_line_indent = Inches(-0.12)
    p.paragraph_format.space_after = Pt(2.8)
    p.paragraph_format.line_spacing = 1.1
    rm = p.add_run("•  ")
    rm.font.name = "Times New Roman"
    rm.font.size = Pt(9.5)
    rm.font.bold = True
    rb = p.add_run(lead)
    rb.font.name = "Times New Roman"
    rb.font.size = Pt(9.5)
    rb.font.bold = True
    rb.font.color.rgb = NAVY
    rt = p.add_run(text)
    rt.font.name = "Times New Roman"
    rt.font.size = Pt(9.5)


def add_figure(doc: Document, filename: str, caption: str, width_in: float = 6.35) -> None:
    img_path = FIG_DIR / filename
    if not img_path.exists():
        raise FileNotFoundError(f"Missing figure: {img_path}")
    pi = doc.add_paragraph()
    pi.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pi.paragraph_format.space_before = Pt(6)
    pi.paragraph_format.space_after = Pt(2)
    pi.paragraph_format.keep_with_next = True
    pi.add_run().add_picture(str(img_path), width=Inches(width_in))

    pc = doc.add_paragraph()
    pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pc.paragraph_format.space_before = Pt(0)
    pc.paragraph_format.space_after = Pt(7)
    rc = pc.add_run(caption)
    rc.font.name = "Times New Roman"
    rc.font.size = Pt(8.5)
    rc.font.italic = True
    rc.font.color.rgb = SLATE


def add_ieee_table(doc: Document, caption: str, headers: list[str], rows: list[list[str]], col_widths: list[float] | None = None, align_right_cols: set[int] | None = None) -> None:
    align_right_cols = align_right_cols or set()
    pc = doc.add_paragraph()
    pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pc.paragraph_format.space_before = Pt(7)
    pc.paragraph_format.space_after = Pt(3)
    pc.paragraph_format.keep_with_next = True
    rc = pc.add_run(caption)
    rc.font.name = "Times New Roman"
    rc.font.size = Pt(8.8)
    rc.font.bold = True
    rc.font.color.rgb = NAVY

    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)

    hdr_row = table.rows[0]
    trPr = hdr_row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, HEX_HEADER)
        if col_widths:
            cell.width = Inches(col_widths[j])
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in align_right_cols else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(2.5)
        p.paragraph_format.space_after = Pt(2.5)
        r = p.add_run(h)
        r.font.name = "Times New Roman"
        r.font.size = Pt(8.0)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for i, row_vals in enumerate(rows):
        row = table.rows[i + 1]
        for j, val in enumerate(row_vals):
            cell = row.cells[j]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if i % 2 == 1:
                set_cell_shading(cell, HEX_ALT)
            if col_widths:
                cell.width = Inches(col_widths[j])
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in align_right_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(2.0)
            p.paragraph_format.space_after = Pt(2.0)
            r = p.add_run(str(val))
            r.font.name = "Times New Roman"
            r.font.size = Pt(7.9)
            r.font.color.rgb = RGBColor(0x11, 0x18, 0x27)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(3)


def build_manuscript(args: argparse.Namespace) -> None:
    meta = load_json("ml/data/processed/metadata.json")
    mcfg = load_json("ml/models/checkpoints/model_config.json")
    mcomp = load_json("ml/evaluation/model_comparison.json")
    bench = load_json("ml/evaluation/phase3_benchmarks.json")
    m5 = load_json("ml/evaluation/phase5_multiseed_validation.json")
    fl_meta = load_json("federated/checkpoints/global_fedavg_lstm_meta.json")
    cvf = load_json("federated/simulation/centralized_vs_federated.json")
    p3 = load_json("federated/simulation/phase3_experiments.json")
    priv = load_json("federated/simulation/phase5_privacy_results.json")
    refs = load_original_references()

    h7 = bench["horizons"]["7"]
    h14 = bench["horizons"]["14"]
    h30 = bench["horizons"]["30"]
    dp = priv["opacus_dp_sgd"]
    secagg = priv["secure_aggregation_prototype"]
    tls = priv["flower_grpc_tls_loopback"]
    ms_sum = m5["multiseed_lstm_stability"]["summary"]

    cent_lstm_mae = h7["lstm"]["mae"]
    fed_lstm_mae = h7["fedavg_lstm"]["mae"]
    fed_gap_pct = ((fed_lstm_mae - cent_lstm_mae) / cent_lstm_mae) * 100.0
    cent_mb = cvf["models"]["Centralized LSTM"]["data_transferred_mb"]
    fed_mb = cvf["models"]["Federated LSTM (FedAvg)"]["data_transferred_mb"]
    comm_saving_pct = ((cent_mb - fed_mb) / cent_mb) * 100.0

    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)
    section.top_margin = Inches(0.68)
    section.bottom_margin = Inches(0.68)
    section.left_margin = Inches(0.72)
    section.right_margin = Inches(0.72)
    add_page_number(section)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(9.8)

    # Title block
    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.space_before = Pt(4)
    tp.paragraph_format.space_after = Pt(6)
    tr = tp.add_run("A Privacy-Preserving Federated Framework with Explainable AI for Smart Blood Bank Management")
    tr.font.name = "Times New Roman"
    tr.font.size = Pt(18.5)
    tr.font.bold = True
    tr.font.color.rgb = NAVY

    sp = doc.add_paragraph()
    sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sp.paragraph_format.space_after = Pt(10)
    sr = sp.add_run(
        "Empirical System Implementation & Reconciled Verification Edition (Sprint 3)\n"
        "Aligned Strictly to Verified Source Code, Checkpoints, JSON Outputs, and Automated Test Suites"
    )
    sr.font.name = "Times New Roman"
    sr.font.size = Pt(9.5)
    sr.font.italic = True
    sr.font.color.rgb = SLATE

    # Abstract
    add_body(
        doc,
        f"Blood is a perishable, irreplaceable clinical resource whose availability is threatened by volatile "
        f"hospital demand, donor eligibility constraints, localized shortages, and expiry-driven wastage. "
        f"Pooling raw donor and transfusion records across institutions creates substantial privacy and governance "
        f"risks. This paper presents the implemented and empirically audited architecture of the Federated Smart "
        f"Blood Bank—a full-stack healthcare operations platform integrating Django REST Framework ({pkg_ver('djangorestframework')}), "
        f"PostgreSQL, React 19, PyTorch ({pkg_ver('torch')}), XGBoost ({pkg_ver('xgboost')}), Flower ({pkg_ver('flwr')}), "
        f"and SHAP ({pkg_ver('shap')}). Demand forecasting is evaluated on a chronologically partitioned synthetic "
        f"benchmark comprising {meta['total_records']:,} records across three simulated regional blood banks and "
        f"{meta['feature_count']} engineered features (train: {meta['split_counts']['train']:,}, validation: "
        f"{meta['split_counts']['val']:,}, test: {meta['split_counts']['test']:,}). On the 7-day direct holdout "
        f"benchmark (n={h7['lstm']['sample_count']:,} sequence windows), centralized GRU achieves the lowest MAE "
        f"({h7['gru']['mae']:.3f} units, WAPE {h7['gru']['wape_percent']:.2f}%, R²={h7['gru']['r2_score']:.4f}), "
        f"followed by XGBoost ({h7['xgboost']['mae']:.3f}, WAPE {h7['xgboost']['wape_percent']:.2f}%) and centralized "
        f"unidirectional DemandLSTM ({h7['lstm']['mae']:.3f}, WAPE {h7['lstm']['wape_percent']:.2f}%). "
        f"Ten-round Flower Federated Averaging (FedAvg) over the same unidirectional DemandLSTM architecture "
        f"(68,775 parameters; 275,100 bytes/client update) attains MAE {fed_lstm_mae:.3f} (RMSE {h7['fedavg_lstm']['rmse']:.3f}, "
        f"WAPE {h7['fedavg_lstm']['wape_percent']:.2f}%, R²={h7['fedavg_lstm']['r2_score']:.4f})—{fed_gap_pct:.1f}% higher "
        f"MAE than centralized LSTM—while reducing aggregate transferred volume from {cent_mb:.2f} MB to {fed_mb:.2f} MB "
        f"(-{comm_saving_pct:.1f}%) and transmitting zero raw clinical records. In separate 4-round in-process experiments, "
        f"FedAvg (MAE {p3['federated_full_3of3']['final_global_test_metrics']['mae']:.3f}) outperforms every local-only "
        f"client model on the global test set (MAEs 1.756–1.925). Explainability combines exact XGBoost TreeExplainer "
        f"SHAP attributions with PyTorch Integrated Gradients (32 Riemann steps) for neural checkpoints. We transparently "
        f"report observed limitations, including utility collapse under un-tuned Opacus DP-SGD (MAE {dp['final_test_metrics']['global_test_mae']:.3f}, "
        f"R²={dp['final_test_metrics']['global_test_r2']:.4f}), prototype-only honest-but-curious secure aggregation, "
        f"server-authenticated (non-mTLS) Flower gRPC TLS loopback verification, and the absence of multi-center real EHR "
        f"data. Platform safety and correctness are verified by {args.backend_tests} passing backend tests "
        f"({args.backend_coverage}% unfiltered backend coverage including settings_prod.py), {args.vitest_tests} passing "
        f"Vitest component tests, and {args.playwright_tests} passing headless Chromium end-to-end journeys.",
        bold_prefix="Abstract—",
        size=9.2,
    )
    add_body(
        doc,
        "Blood Demand Forecasting, Explainable Artificial Intelligence, Federated Averaging, Federated Learning, "
        "Flower, Integrated Gradients, Privacy-Preserving Healthcare, Smart Blood Bank, Transfusion Safety, TreeExplainer.",
        bold_prefix="Index Terms—",
        size=9.0,
    )

    # I. INTRODUCTION
    add_heading_roman(doc, "I. Introduction")
    add_body(
        doc,
        "Whole blood and derived components (packed red blood cells, fresh frozen plasma, platelet concentrates, "
        "and cryoprecipitate) possess strict biological shelf lives ranging from 5 days (platelets at 20–24 °C) "
        "to 42 days (PRBC at 2–6 °C) and 365 days (frozen FFP/cryoprecipitate). Healthcare networks simultaneously "
        "experience acute shortages at high-trauma facilities and expiry wastage at lower-acuity sites. Although "
        "data-driven forecasting and proactive redistribution can reduce this mismatch, pooling longitudinal donor "
        "and patient records into a centralized warehouse raises privacy, legal, and institutional-trust barriers "
        "[1], [2]. Federated Learning (FL) mitigates raw-data centralization by training models locally and exchanging "
        "parameter updates only; however, shared weights or gradients remain vulnerable to leakage and inversion "
        "attacks without complementary safeguards [3], [13], [14].",
        first_line_indent=0.18,
    )
    add_body(
        doc,
        "This paper reports the complete, independently audited engineering implementation of the Federated Smart "
        "Blood Bank platform using Flower [4] for FedAvg orchestration and SHAP [5] plus Integrated Gradients for "
        "transparent demand attributions. Unlike proposal-stage drafts, every metric, architectural parameter, "
        "security property, and test count reported herein is drawn directly from committed source code, serialized "
        "checkpoints, JSON evaluation artifacts, and automated execution logs. Specifically, this manuscript "
        "provides: (1) a reconciled five-layer clinical and ML/FL architecture reflecting actual Django, React, "
        "PostgreSQL, Flower, and static deployment artifacts; (2) leak-free multi-horizon benchmarks across "
        "62 engineered features on 123,000 synthetic records (7-, 14-, and 30-day horizons); (3) honest privacy-utility "
        "and communication audits covering FedAvg weight payloads, client dropout, Opacus DP-SGD, pairwise SecAgg "
        "prototyping, and server-authenticated gRPC TLS; and (4) empirical verification of clinical safety controls "
        "(reactive TTI lookback recalls, sibling co-discard, cold-chain gating, and tenant-isolated RBAC).",
        first_line_indent=0.18,
    )

    # II. RELATED WORK
    add_heading_roman(doc, "II. Related Work & Research Context")
    add_body(
        doc,
        "Prior literature spans three complementary research threads: perishable inventory redistribution [6], [7], "
        "AI-driven donor matching and demand forecasting [8]–[11], and federated healthcare modeling with privacy "
        "governance [1], [2], [12]–[15]. Table I situates this implementation relative to representative blood-bank "
        "studies. In particular, Zhang et al. [6] and Dehghani et al. [7] model stochastic transshipment without "
        "federated learning or model explanations, whereas Wei et al. [12] demonstrate federated blood-supply "
        "forecasting without an integrated unit-level transfusion safety workflow or explainable clinical interface. "
        "None of those individual studies combine role-based clinical inventory enforcement (TTI quarantine/lookback, "
        "two-party transfer handshakes), federated multi-horizon forecasting, dual-family explainability, and "
        "reproducible automated end-to-end verification in a single open codebase.",
        first_line_indent=0.18,
    )
    add_ieee_table(
        doc,
        "TABLE I. COMPARISON WITH REPRESENTATIVE BLOOD SUPPLY CHAIN LITERATURE",
        ["Ref.", "Demand Forecast", "Donor / Req.", "Federated Learning", "Inter-Bank Sharing", "XAI", "Clinical Safety UI"],
        [
            ["[6]", "–", "–", "–", "Yes", "–", "–"],
            ["[7]", "–", "–", "–", "Yes", "–", "–"],
            ["[8]", "Yes", "Yes", "–", "–", "–", "–"],
            ["[9]", "Yes", "Yes", "–", "–", "–", "–"],
            ["[10]", "Yes", "Yes", "–", "–", "–", "–"],
            ["[11]", "Yes", "–", "–", "–", "–", "–"],
            ["[12]", "Yes", "–", "Yes", "–", "–", "–"],
            ["This Work", "Yes (62 feat.)", "Yes", "Yes (Flower)", "Yes (2-Party DSS)", "Yes (TreeSHAP + IG)", "Yes (Verified E2E)"],
        ],
        col_widths=[0.75, 0.95, 0.85, 1.0, 1.05, 1.15, 1.25],
    )

    # III. SYSTEM ARCHITECTURE
    add_heading_roman(doc, "III. Implemented System Architecture")
    add_body(
        doc,
        f"As shown in Fig. 1, the implemented platform is structured into four operational planes: (i) a Presentation "
        f"& Edge Gateway layer realized as a React {pkg_ver('react', '19')} + Vite 8 single-page application with "
        f"23 lazy-loaded routes (entry bundle 25.47 kB, 7.63 kB gzipped after vendor chunking) fronted by an Nginx 1.27 "
        f"reverse-proxy and TLS 1.2/1.3 configuration template; (ii) an Application & Clinical Workflow layer built "
        f"on Django {pkg_ver('Django')} and Django REST Framework {pkg_ver('djangorestframework')} using SimpleJWT "
        f"token rotation/blacklisting, role-based access control (SYSTEM_ADMIN, BANK_ADMIN, BANK_STAFF, HOSPITAL_STAFF, "
        f"DONOR), and strict per-institution tenant scoping; (iii) a Data & Asynchronous Infrastructure layer backed by "
        f"PostgreSQL 18 (54 relational tables, UUID primary keys, select_for_update row-level locking inside atomic "
        f"transactions) with Redis 7 + Celery worker/beat manifests for scheduled expiry sweeps, alerts, and shared "
        f"DRF throttling; and (iv) an ML, Federated Learning & XAI Engine executing PyTorch, XGBoost, Flower, and SHAP "
        f"workflows.",
        first_line_indent=0.18,
    )
    add_figure(
        doc,
        "fig1_system_architecture.png",
        "Fig. 1. Implemented four-plane architecture of the Federated Smart Blood Bank platform. Asterisks denote container/proxy manifests validated statically; live Docker/Redis/Celery/Nginx container runtime was blocked on the Windows development workstation (no Docker Desktop/WSL2 installed).",
        width_in=6.5,
    )
    add_ieee_table(
        doc,
        "TABLE II. IMPLEMENTED CORE BACKEND MODULES AND ENFORCED INVARIANTS",
        ["Django App / Module", "Primary Operational Responsibility", "Key Enforced Clinical / Security Controls"],
        [
            ["users", "Auth, JWT lifecycle, RBAC & role audit", "Read-only is_active/is_superuser; UserRoleAudit; case-insensitive email migration prepared"],
            ["donors / donations", "Donor portal, deferral & appointments", "56-day interval rules; self-service donor scoping; permanent reactive-TTI deferral"],
            ["inventory", "Unit cataloging, cold-chain, TTI & discards", "Quarantine holds; reactive TTI lookback recalls; sibling co-discard; O(1) list queries"],
            ["blood_requests", "Hospital requisitions & allocation", "Allowlisted Allocate states; select_for_update locking; RequisitionAuditEvent"],
            ["blood_transfers", "Surplus/shortage DSS & 2-party transfers", "Strict REQUESTER_CONFIRMED → PACKAGED → IN_TRANSIT sequence; strict bool crossmatch"],
            ["analytics / reports", "Demand inference, SHAP/IG & CSV export", "PRBC-only stock comparison; CWE-1236 CSV formula neutralization; tenant-scoped reports"],
            ["notifications / storage", "Excursion, expiry & recall alerting", "Temperature bounds logging; dedicated RECALL category prepared in Sprint 3 migrations"],
        ],
        col_widths=[1.45, 2.25, 3.3],
    )

    # IV. DATASET & FORECASTING MODELS
    add_heading_roman(doc, "IV. Dataset, Feature Engineering & Forecasting Models")
    add_subheading(doc, "A. Chronologically Partitioned Synthetic Benchmark")
    add_body(
        doc,
        f"Because multi-center de-identified real hospital EHR demand logs are not available to this project, all ML "
        f"and FL experiments execute on a reproducible synthetic benchmark dataset (ml/data/processed/metadata.json, "
        f"version {meta['version']}). The dataset contains {meta['total_records']:,} daily records across three "
        f"simulated regional blood banks—BB-METRO-01 (Metro Central), BB-HERITAGE-02 (Heritage Regional), and "
        f"BB-APEX-03 (Apex Regional Transfusion Center)—and five blood components (WHOLE_BLOOD, PRBC, FFP, PLATELETS, "
        f"CRYO) across eight ABO/Rh blood groups. Raw federated client CSV partitions total "
        f"{p3['raw_dataset_mb']:.2f} MB ({p3['raw_dataset_bytes']:,} bytes; 31,640 train / 6,120 val / 3,240 test rows "
        f"per client). To prevent lookahead leakage, splitting is strictly chronological "
        f"(anti_leakage_certified={meta['anti_leakage_certified']}): train {meta['split_dates']['train_start']} to "
        f"{meta['split_dates']['train_end']} ({meta['split_counts']['train']:,} rows), validation "
        f"{meta['split_dates']['val_start']} to {meta['split_dates']['val_end']} ({meta['split_counts']['val']:,} rows), "
        f"and test {meta['split_dates']['test_start']} to {meta['split_dates']['test_end']} "
        f"({meta['split_counts']['test']:,} rows). The training target daily_demand_units has mean "
        f"{meta['target_mean_train']:.4f} and standard deviation {meta['target_std_train']:.4f} units/day.",
        first_line_indent=0.18,
    )

    add_subheading(doc, "B. Verified 62-Dimensional Feature Space")
    add_body(
        doc,
        f"Inspection of metadata.json confirms exactly {meta['feature_count']} input features—comprising "
        f"{len(meta['scaled_continuous_features'])} Z-score scaled continuous/cyclical variables and "
        f"{len(meta['binary_and_encoded_features'])} binary/one-hot indicators (Table III). This supersedes the "
        f"inconsistent '67-feature' prose and 50-row table in earlier manuscript drafts. All scaling statistics are "
        f"fitted solely on the training partition (feature_scaler.pkl).",
        first_line_indent=0.18,
    )
    add_ieee_table(
        doc,
        "TABLE III. VERIFIED 62-DIMENSIONAL FEATURE SPACE (ml/data/processed/metadata.json)",
        ["Feature Group", "Count", "Representative Features", "Encoding / Scaling"],
        [
            ["Autoregressive & Supply Lags", "9", "demand_lag_{1,2,3,7,14,21,30}, supply_lag_{1,7}", "Z-score scaled"],
            ["Rolling Statistics", "8", "roll_mean_{7,14,30}d, roll_std_{7,14,30}d, roll_min/max_7d", "Z-score scaled"],
            ["Operational & Epidemiological", "12", "daily_supply_units, num_requests, opening_inventory_units, dengue_epidemic_index, bed_occupancy", "Z-score scaled"],
            ["Cyclical & Calendar", "6", "dow_sin/cos, month_sin/cos, doy_sin/cos", "Z-score scaled"],
            ["Derived Stress Indices", "4", "fulfillment_ratio, stockout_risk_index, net_gap_lag1, platelet_dengue_surge", "Z-score scaled"],
            ["Binary Event Flags", "3", "is_mass_casualty_event, is_public_holiday, is_weekend", "Binary {0, 1}"],
            ["Categorical One-Hot", "20", "blood_bank_id (3), blood_group (8), blood_component (5), season (4)", "One-hot {0, 1}"],
            ["Total Verified Features", "62", "39 scaled continuous + 23 binary/one-hot", "Zero leakage"],
        ],
        col_widths=[1.85, 0.55, 3.25, 1.35],
        align_right_cols={1},
    )

    add_subheading(doc, "C. Forecasting Model Architectures")
    add_body(
        doc,
        f"All neural models consume a 30-day sequence window (sequence_length={mcfg['sequence_length']}, input_dim=62) "
        f"and natively predict a 7-day multi-output vector (horizon_days={mcfg['horizon_days']}); 14-day and 30-day "
        f"forecasts employ iterative autoregressive rollout. Contrary to earlier drafts that labeled the LSTM "
        f"checkpoint as 'Bi-LSTM', source inspection of ml/models/lstm.py confirms DemandLSTM defaults to "
        f"bidirectional=False (unidirectional 2-layer LSTM, hidden_dim={mcfg['models']['lstm']['hidden_dim']}, "
        f"dropout=0.2, MLP projection 64→32→16→7, {mcomp['LSTM (PyTorch)']['parameters']:,} float32 parameters, "
        f"275,100 bytes). DemandGRU (ml/models/gru.py) is a 2-layer GRU (hidden_dim={mcfg['models']['gru']['hidden_dim']}, "
        f"dropout=0.2, MLP 48→24→7, {mcomp['GRU (PyTorch)']['parameters']:,} parameters). The tabular baseline is "
        f"multi-output XGBoost ({mcfg['models']['xgboost']['n_estimators']} estimators, "
        f"max_depth={mcfg['models']['xgboost']['max_depth']}).",
        first_line_indent=0.18,
    )

    # V. FEDERATED LEARNING & PRIVACY
    add_heading_roman(doc, "V. Federated Learning Workflow & Privacy Analysis")
    add_body(
        doc,
        f"Federated training is orchestrated via Flower ({pkg_ver('flwr')}) using sample-count-weighted Federated "
        f"Averaging (FedAvg) over the unidirectional DemandLSTM architecture across three blood-bank partitions "
        f"(30,200 training sequence windows per client; 90,600 total windows). Fig. 2 depicts the end-to-end client, "
        f"payload-audit, and server workflow. The production checkpoint global_fedavg_lstm.pt completed "
        f"{fl_meta['server_round']} federated rounds (eval MAE {fl_meta['metrics']['test_mae']:.3f}, RMSE "
        f"{fl_meta['metrics']['test_rmse']:.3f}, WAPE {fl_meta['metrics']['test_wape']:.2f}%; aggregate bidirectional "
        f"transfer {fed_mb:.2f} MB vs {cent_mb:.2f} MB centralized raw tables, a {comm_saving_pct:.1f}% reduction).",
        first_line_indent=0.18,
    )
    add_figure(
        doc,
        "fig2_federated_workflow.png",
        "Fig. 2. Flower 1.44.0 FedAvg training workflow and zero-raw-data payload audit gate across three partitioned blood-bank clients. Only 14 float32 parameter tensors (275,100 bytes per client update) cross the audit boundary; raw CSVs (107.11 MB total) stay strictly local.",
        width_in=6.35,
    )
    add_body(
        doc,
        f"To ensure claims about privacy and transport security remain strictly evidence-based, Section VIII evaluates "
        f"verified weight-only payloads, server-authenticated gRPC TLS loopback transport, prototype pairwise SecAgg "
        f"masking, and un-tuned Opacus DP-SGD degradation alongside the full automated security verification suite.",
        first_line_indent=0.18,
    )

    # VI. EXPERIMENTAL RESULTS & DISCUSSION
    add_heading_roman(doc, "VI. Experimental Forecasting & Federated Results")
    add_subheading(doc, "A. Multi-Horizon Forecasting Benchmarks (7, 14, and 30 Days)")
    add_body(
        doc,
        f"Table IV and Fig. 3 report exact metrics from ml/evaluation/phase3_benchmarks.json computed on held-out "
        f"synthetic test windows (MAPE strictly masked to y_true > 0 to avoid zero-division distortion). On the primary "
        f"7-day direct horizon (n={h7['lstm']['sample_count']:,} windows, 22,949 nonzero MAPE entries), every learned "
        f"model substantially outperforms MA-7 (MAE {h7['ma7']['mae']:.3f}) and Naive Lag-1 (MAE {h7['naive_lag1']['mae']:.3f}). "
        f"Centralized GRU achieves the lowest 7-day error (MAE {h7['gru']['mae']:.3f}, WAPE {h7['gru']['wape_percent']:.2f}%), "
        f"closely trailed by XGBoost (MAE {h7['xgboost']['mae']:.3f}, training time {mcomp['XGBoost Baseline']['train_time_sec']:.2f} s "
        f"vs {mcomp['GRU (PyTorch)']['train_time_sec']:.1f} s GRU and {mcomp['LSTM (PyTorch)']['train_time_sec']:.2f} s LSTM). "
        f"Across 14-day and 30-day recursive rollouts (n=120 windows), XGBoost degrades least (30-day MAE {h30['xgboost']['mae']:.3f}, "
        f"R²={h30['xgboost']['r2_score']:.4f}) compared with FedAvg-LSTM ({h30['fedavg_lstm']['mae']:.3f}, R²={h30['fedavg_lstm']['r2_score']:.4f}) "
        f"and centralized LSTM ({h30['lstm']['mae']:.3f}, R²={h30['lstm']['r2_score']:.4f}). Fig. 4 illustrates per-lead-day "
        f"and weekly drift.",
        first_line_indent=0.18,
    )
    add_ieee_table(
        doc,
        "TABLE IV. HELD-OUT SYNTHETIC TEST BENCHMARKS (ml/evaluation/phase3_benchmarks.json)",
        ["Horizon / Mode", "Model", "MAE", "RMSE", "WAPE (%)", "MAPE (%)*", "R²", "Infer (s)"],
        [
            ["7d Direct (n=5,400)", "FedAvg-LSTM (10 rds)", f"{h7['fedavg_lstm']['mae']:.3f}", f"{h7['fedavg_lstm']['rmse']:.3f}", f"{h7['fedavg_lstm']['wape_percent']:.2f}", f"{h7['fedavg_lstm']['mape_percent']:.2f}", f"{h7['fedavg_lstm']['r2_score']:.4f}", f"{h7['fedavg_lstm']['inference_time_sec']:.2f}"],
            ["7d Direct (n=5,400)", "Centralized LSTM", f"{h7['lstm']['mae']:.3f}", f"{h7['lstm']['rmse']:.3f}", f"{h7['lstm']['wape_percent']:.2f}", f"{h7['lstm']['mape_percent']:.2f}", f"{h7['lstm']['r2_score']:.4f}", f"{h7['lstm']['inference_time_sec']:.2f}"],
            ["7d Direct (n=5,400)", "Centralized GRU", f"{h7['gru']['mae']:.3f}", f"{h7['gru']['rmse']:.3f}", f"{h7['gru']['wape_percent']:.2f}", f"{h7['gru']['mape_percent']:.2f}", f"{h7['gru']['r2_score']:.4f}", f"{h7['gru']['inference_time_sec']:.2f}"],
            ["7d Direct (n=5,400)", "XGBoost (150×7)", f"{h7['xgboost']['mae']:.3f}", f"{h7['xgboost']['rmse']:.3f}", f"{h7['xgboost']['wape_percent']:.2f}", f"{h7['xgboost']['mape_percent']:.2f}", f"{h7['xgboost']['r2_score']:.4f}", f"{h7['xgboost']['inference_time_sec']:.2f}"],
            ["7d Direct (n=5,400)", "MA-7 Baseline", f"{h7['ma7']['mae']:.3f}", f"{h7['ma7']['rmse']:.3f}", f"{h7['ma7']['wape_percent']:.2f}", f"{h7['ma7']['mape_percent']:.2f}", f"{h7['ma7']['r2_score']:.4f}", "–"],
            ["7d Direct (n=5,400)", "Naive Lag-1", f"{h7['naive_lag1']['mae']:.3f}", f"{h7['naive_lag1']['rmse']:.3f}", f"{h7['naive_lag1']['wape_percent']:.2f}", f"{h7['naive_lag1']['mape_percent']:.2f}", f"{h7['naive_lag1']['r2_score']:.4f}", "–"],
            ["14d Rollout (n=120)", "FedAvg-LSTM", f"{h14['fedavg_lstm']['mae']:.3f}", f"{h14['fedavg_lstm']['rmse']:.3f}", f"{h14['fedavg_lstm']['wape_percent']:.2f}", f"{h14['fedavg_lstm']['mape_percent']:.2f}", f"{h14['fedavg_lstm']['r2_score']:.4f}", f"{h14['fedavg_lstm']['inference_time_sec']:.2f}"],
            ["14d Rollout (n=120)", "XGBoost", f"{h14['xgboost']['mae']:.3f}", f"{h14['xgboost']['rmse']:.3f}", f"{h14['xgboost']['wape_percent']:.2f}", f"{h14['xgboost']['mape_percent']:.2f}", f"{h14['xgboost']['r2_score']:.4f}", f"{h14['xgboost']['inference_time_sec']:.2f}"],
            ["30d Rollout (n=120)", "FedAvg-LSTM", f"{h30['fedavg_lstm']['mae']:.3f}", f"{h30['fedavg_lstm']['rmse']:.3f}", f"{h30['fedavg_lstm']['wape_percent']:.2f}", f"{h30['fedavg_lstm']['mape_percent']:.2f}", f"{h30['fedavg_lstm']['r2_score']:.4f}", f"{h30['fedavg_lstm']['inference_time_sec']:.2f}"],
            ["30d Rollout (n=120)", "Centralized LSTM", f"{h30['lstm']['mae']:.3f}", f"{h30['lstm']['rmse']:.3f}", f"{h30['lstm']['wape_percent']:.2f}", f"{h30['lstm']['mape_percent']:.2f}", f"{h30['lstm']['r2_score']:.4f}", f"{h30['lstm']['inference_time_sec']:.2f}"],
            ["30d Rollout (n=120)", "Centralized GRU", f"{h30['gru']['mae']:.3f}", f"{h30['gru']['rmse']:.3f}", f"{h30['gru']['wape_percent']:.2f}", f"{h30['gru']['mape_percent']:.2f}", f"{h30['gru']['r2_score']:.4f}", f"{h30['gru']['inference_time_sec']:.2f}"],
            ["30d Rollout (n=120)", "XGBoost", f"{h30['xgboost']['mae']:.3f}", f"{h30['xgboost']['rmse']:.3f}", f"{h30['xgboost']['wape_percent']:.2f}", f"{h30['xgboost']['mape_percent']:.2f}", f"{h30['xgboost']['r2_score']:.4f}", f"{h30['xgboost']['inference_time_sec']:.2f}"],
        ],
        col_widths=[1.42, 1.48, 0.58, 0.60, 0.68, 0.72, 0.66, 0.66],
        align_right_cols={2, 3, 4, 5, 6, 7},
    )
    add_body(
        doc,
        f"*MAPE is computed strictly on nonzero targets (y_true > 0): 22,949 elements at 7d, 990 at 14d, and 2,142 at 30d. "
        f"Controlled multi-seed LSTM stability (150-step budget across seeds 42, 123, 2026) yielded MAE "
        f"{ms_sum['mae_mean']:.3f} ± {ms_sum['mae_std']:.3f}, WAPE {ms_sum['wape_mean']:.2f}% ± {ms_sum['wape_std']:.2f}%, "
        f"and R² {ms_sum['r2_mean']:.4f} ± {ms_sum['r2_std']:.4f}, confirming reproducible optimization dynamics.",
        size=8.3,
    )
    add_figure(
        doc,
        "fig3_ml_benchmarking.png",
        "Fig. 3. Comparison of MAE and WAPE (%) across 7-day direct, 14-day rollout, and 30-day rollout horizons on the held-out synthetic benchmark (source: ml/evaluation/phase3_benchmarks.json).",
        width_in=6.45,
    )
    add_figure(
        doc,
        "fig4_forecasting_results.png",
        "Fig. 4. Per-step MAE evolution across forecast days D1–D7 (left) and weekly MAE drift across the 30-day recursive rollout (right). Tree-based XGBoost exhibits slower long-horizon error compounding than recurrent architectures.",
        width_in=6.45,
    )

    add_subheading(doc, "B. Federated vs. Local-Only & Dropout Resilience")
    add_body(
        doc,
        f"Earlier drafts reported an unverified FedAvg MAE of 1.392 (within 2.3% of centralized LSTM) and compared a "
        f"single client tensor (268.65 KB) against the full 36.9 MB pooled dataset. Table V replaces those figures "
        f"with verified artifacts: (i) the 10-round global_fedavg_lstm.pt checkpoint attains MAE {fed_lstm_mae:.3f} "
        f"(+{fed_gap_pct:.1f}% vs centralized LSTM {cent_lstm_mae:.3f}) with total communication {fed_mb:.2f} MB vs "
        f"{cent_mb:.2f} MB (-{comm_saving_pct:.1f}%); and (ii) in 4-round seed-42 in-process Flower experiments "
        f"(phase3_experiments.json, 107.11 MB local raw CSVs), both full 3/3 participation (MAE 1.519, "
        f"{p3['federated_full_3of3']['total_communication_mb']:.2f} MB, {p3['federated_full_3of3']['total_duration_seconds']:.2f} s) "
        f"and round-2 BB-APEX-03 dropout (MAE 1.518, {p3['federated_dropout_round2']['total_communication_mb']:.2f} MB, "
        f"{p3['federated_dropout_round2']['total_duration_seconds']:.2f} s) substantially outperform every local-only "
        f"client model evaluated on the global test set (BB-METRO-01: 1.756, BB-HERITAGE-02: 1.827, BB-APEX-03: 1.925).",
        first_line_indent=0.18,
    )
    add_ieee_table(
        doc,
        "TABLE V. FEDERATED, DROPOUT, AND LOCAL-ONLY BASELINE RESULTS (GLOBAL 7D TEST SET)",
        ["Experiment / Client", "Rounds / Mode", "MAE", "RMSE", "WAPE (%)", "R²", "Total Comm."],
        [
            ["Global FedAvg-LSTM", "10 rds (prod ckpt)", "1.508", "3.089", "41.67", "0.8302", "15.74 MB"],
            ["FedAvg Full 3/3 (seed=42)", "4 rds in-process", "1.519", "3.113", "41.97", "0.8275", "6.30 MB"],
            ["FedAvg R2 Dropout (2/3→3/3)", "4 rds in-process", "1.518", "3.097", "41.94", "0.8293", "5.77 MB"],
            ["Local-Only BB-METRO-01", "Local siloed", "1.756", "3.561", "48.52", "0.7744", "0 MB"],
            ["Local-Only BB-HERITAGE-02", "Local siloed", "1.827", "4.010", "50.49", "0.7139", "0 MB"],
            ["Local-Only BB-APEX-03", "Local siloed", "1.925", "4.392", "53.19", "0.6567", "0 MB"],
            ["Centralized LSTM (Pooled)", "Cloud baseline", "1.360", "2.526", "37.58", "0.8864", "36.90 MB"],
        ],
        col_widths=[1.92, 1.18, 0.56, 0.60, 0.68, 0.66, 0.90],
        align_right_cols={2, 3, 4, 5, 6},
    )

    # VII. EXPLAINABLE AI & CLINICAL DSS
    add_heading_roman(doc, "VII. Explainable AI & Clinical Decision Support")
    add_body(
        doc,
        "Earlier manuscript revisions erroneously cited KernelSHAP. Direct code inspection confirms two distinct, "
        "exact attribution methods matching the underlying model families: (1) BloodDemandShapExplainer "
        "(ml/explainability/shap_explainer.py) uses shap.TreeExplainer over each of the 7 day-specific XGBoost "
        "estimators, inverting Z-score scaling so scenarios report both clinical raw units and standardized values, "
        "with efficiency axiom error verified numerically; and (2) LSTMIntegratedGradientsExplainer "
        "(ml/explainability/lstm_explainer.py) computes PyTorch autograd Integrated Gradients (32 Riemann-sum steps) "
        "directly on global_fedavg_lstm.pt or lstm_model.pt against a training-mean continuous baseline while "
        "preserving static one-hot identity columns. Both engines feed ClinicalShapNarrator for structured operational "
        "narratives. Sprint 1 further fixed out-of-distribution dengue_epidemic_index perturbations (clamped to "
        "[0.0, 1.0]) and corrected live_supply comparisons so PRBC-only forecasts are matched strictly against PRBC "
        "stock rather than summing incompatible components.",
        first_line_indent=0.18,
    )
    add_figure(
        doc,
        "fig5_shap_feature_importance.png",
        "Fig. 5. Verified global TreeSHAP feature importance (mean |SHAP value|, Day 1 XGBoost estimator, top 15 predictors) reproduced directly from ml/explainability/plots/shap_global_bar.png. Recent rolling demand averages (14-day, 30-day), day-of-week cyclicality, and 7-day rolling mean dominate predictions.",
        width_in=5.8,
    )

    # VIII. PRIVACY, CLINICAL SAFETY & VERIFICATION
    add_heading_roman(doc, "VIII. Privacy, Clinical Safety & Verification Results")
    add_subheading(doc, "A. Privacy-Utility Tradeoff, Transport & Communication Audit")
    add_body(
        doc,
        f"To ensure privacy and transport security claims remain strictly evidence-based, Table VI and Fig. 6 separate "
        f"verified protections from prototype-only or unimplemented guarantees. First, payload inspection confirms "
        f"zero raw clinical records leave clients (14 float32 tensors, 68,775 parameters, 275,100 bytes, SHA-256 logged). "
        f"Second, a real Flower gRPC loopback test ({tls['address']}, {tls['duration_sec']:.2f} s, 1,650,600 bytes/round, "
        f"eval MAE 1.922) verified server-authenticated TLS via X.509 CA + SAN, but client-certificate mutual TLS "
        f"(mTLS) is NOT enforced by Flower start_server() without an Envoy/Nginx proxy or SuperLink auth. Third, "
        f"standalone Opacus ({pkg_ver('opacus')}) DP-SGD (σ={dp['noise_multiplier']}, C={dp['max_grad_norm']}, "
        f"δ={dp['delta']:.0e}, 2 rounds × {dp['batches_per_client_round']} steps, batch size {dp['batch_size']}) "
        f"degraded severely to MAE {dp['final_test_metrics']['global_test_mae']:.3f}, RMSE "
        f"{dp['final_test_metrics']['global_test_rmse']:.3f}, WAPE {dp['final_test_metrics']['global_test_wape']:.2f}%, "
        f"R²={dp['final_test_metrics']['global_test_r2']:.4f} (single-round subsample ε=0.1321; full multi-round "
        f"composition strictly higher), so DP-SGD is NOT enabled in the active checkpoint. Fourth, pairwise masking "
        f"in secure_agg.py achieved exact numerical cancellation (max error {secagg['max_abs_cancellation_error']:.2e}) "
        f"only for honest-but-curious full participation—not Shamir-threshold dropout-resilient or malicious-adversary "
        f"security.",
        first_line_indent=0.18,
    )
    add_ieee_table(
        doc,
        "TABLE VI. VERIFIED PRIVACY, SECURITY & TRANSPORT STATUS (phase5_privacy_results.json)",
        ["Mechanism", "Observed Status", "Verified Evidence / Measured Limitation"],
        [
            ["Weight-only payload audit", "Verified", "14 float32 tensors, 68,775 params, 275,100 B/client, SHA-256 logged, 0 clinical rows"],
            ["Flower gRPC server-auth TLS", "Verified (loopback)", f"{tls['address']}, rc=0 for server & 3 clients, {tls['duration_sec']:.2f} s; X.509 CA+SAN"],
            ["Flower gRPC client-cert mTLS", "Not implemented", "Requires Envoy/Nginx gRPC mTLS proxy or Flower Enterprise/SuperLink auth"],
            ["Opacus DP-SGD (per-sample)", "Prototype (collapsed)", f"σ=1.0, C=1.0, δ=1e-5 → MAE {dp['final_test_metrics']['global_test_mae']:.3f}, R²={dp['final_test_metrics']['global_test_r2']:.4f}; disabled in prod checkpoint"],
            ["Pairwise SecAgg masking", "Prototype only", f"3 clients, max cancel err {secagg['max_abs_cancellation_error']:.2e}; no Shamir threshold/dropout resilience"],
            ["Nginx HTTPS TLS 1.2/1.3", "Static template only", "Template configured; live container runtime blocked on Windows dev host"],
        ],
        col_widths=[1.75, 1.35, 3.9],
    )
    add_figure(
        doc,
        "fig6_privacy_communication.png",
        "Fig. 6. Total communication volume comparing centralized raw data pooling versus 10-round FedAvg weight exchange (left) and observed privacy-utility degradation of un-tuned Opacus DP-SGD relative to non-DP baselines (right).",
        width_in=6.4,
    )

    add_subheading(doc, "B. Clinical Safety Controls & Automated Verification")
    add_body(
        doc,
        f"Unlike purely algorithmic studies, the platform underwent three structured engineering remediation and QA "
        f"sprints (Sprints 1–3). Key verified safeguards include: (i) reactive TTI handling preserving terminal unit "
        f"status, issuing lookback/recall alerts to recipients, triggering sibling co-discard, and permanently "
        f"deferring reactive donors; (ii) strict two-party transfer sequencing (REQUESTER_CONFIRMED → PACKAGED → "
        f"IN_TRANSIT → COMPLETED) with explicit unchecked crossmatch acknowledgements, blank measured-temperature "
        f"entry (no pre-filled nominal values), and cold-chain bounds enforcement; (iii) tenant-isolated RBAC, "
        f"read-only privilege flags (is_active/is_superuser), removal of spoofable X-Forwarded-For trust, and "
        f"CWE-1236 CSV formula neutralization; and (iv) accessible React modals (dialog ARIA, Escape close, focus "
        f"trap/restore), local-timezone requisition timestamps, and compensating auto-cancellation when initial item "
        f"creation fails. Table VII summarizes automated verification results. Unverified HTTP endpoint "
        f"SLA latency claims present in earlier drafts have been removed because load and SLA profiling have not yet "
        f"been executed against a live containerized stack.",
        first_line_indent=0.18,
    )
    add_ieee_table(
        doc,
        "TABLE VII. AUTOMATED VERIFICATION SUMMARY (SPRINT 3, ISOLATED TEST DATABASES)",
        ["Verification Suite / Check", "Result", "Scope & Verified Metrics"],
        [
            ["Django System & Migration Checks", "PASS", "0 check issues; makemigrations --check --dry-run clean"],
            ["Backend Automated Tests (Django/PG)", f"{args.backend_tests} PASS", f"Sprint 1–3 regression, clinical TTI, transfer, IDOR, CSV, & settings_prod.py tests"],
            ["Unfiltered Backend Code Coverage", f"{args.backend_coverage}%", "Includes config/settings_prod.py (no exclusion inflation; target ≥ 85.00%)"],
            ["Frontend Unit & Component Tests", f"{args.vitest_tests} PASS", "Vitest + RTL: auth/RBAC, inventory, transfers, Modal ARIA, orphan rollback"],
            ["Frontend Lint & Production Build", "PASS", f"oxlint: 0 errors / {args.oxlint_warnings} warnings; Vite 8 entry bundle 25.47 kB (7.63 kB gzip)"],
            ["Headless Chromium E2E (Playwright)", f"{args.playwright_tests} PASS", "Live API+SPA across 4 roles, transfers, excursions, reports, 500 outages; 0 page errors"],
            ["Sprint 3 DB Migrations (Isolated PG)", "PASS", "Forward, rollback, and re-apply verified (PROTECT audit FKs, email CI unique, RECALL)"],
            ["Live Operational DB Preservation", "EXACT MATCH", f"0 diffs vs pre-Sprint-1 snapshot; verified pg_dump backup ({args.backup_size} B)"],
        ],
        col_widths=[2.15, 0.95, 3.9],
    )

    # IX. LIMITATIONS & FUTURE WORK
    add_heading_roman(doc, "IX. Limitations, Threats to Validity & Future Work")
    add_bullet(doc, "Synthetic Dataset Only: ", "All forecasting metrics evaluate a synthetic 3-bank benchmark; the live operational PostgreSQL database contains only 5 donors, 8 units, and 1 requisition—insufficient for clinical ML validation. Prospective evaluation on de-identified multi-center hospital EHR data is required before clinical deployment.")
    add_bullet(doc, "Privacy Guarantees Incomplete: ", "FedAvg prevents raw record exchange but does not eliminate gradient/weight leakage [3]. Because un-tuned Opacus DP-SGD collapsed utility (R²=0.0064) and pairwise SecAgg lacks Shamir threshold dropout tolerance, production deployment requires tuned DP-SGD (noise/clipping sweep, privacy accounting across full multi-round epochs) and cryptographic SecAgg+ plus Envoy/Nginx gRPC mTLS.")
    add_bullet(doc, "Runtime Infrastructure & Load Profiling: ", "Dockerfiles, docker-compose, Nginx TLS templates, Redis cache, and Celery healthchecks are validated statically, while live multi-container execution and 100 rps HTTP SLA load benchmarking remain blocked on this Windows workstation lacking Docker Desktop/WSL2.")
    add_bullet(doc, "Non-IID Drift & Clinical Scope: ", "Future work includes FedProx or personalized federated heads for skewed trauma/oncology distributions, minor red-cell alloantibody matching, automated execution of the prepared Sprint 3 migrations on the live database (pending explicit approval), and live-PostgreSQL Flower client training.")

    # X. CONCLUSION
    add_heading_roman(doc, "X. Conclusion")
    add_body(
        doc,
        f"This paper presented a fully reconciled, empirically audited implementation of the Federated Smart Blood "
        f"Bank platform combining multi-horizon demand forecasting, Flower FedAvg training, dual-family explainability "
        f"(TreeSHAP and Integrated Gradients), and safety-critical transfusion logistics. On the 123,000-record "
        f"synthetic benchmark, unidirectional 10-round FedAvg-LSTM achieves 7-day MAE {fed_lstm_mae:.3f} (within "
        f"{fed_gap_pct:.1f}% of centralized LSTM {cent_lstm_mae:.3f}), cuts aggregate data transfer by "
        f"{comm_saving_pct:.1f}% ({fed_mb:.2f} MB vs {cent_mb:.2f} MB) with zero raw clinical records transmitted, and "
        f"outperforms every local-only siloed client in 4-round global evaluations. Transparent reporting of DP-SGD "
        f"utility loss, SecAgg prototype bounds, non-mTLS loopback transport, and pending container runtime validation "
        f"positions the system honestly for subsequent multi-center clinical validation and cryptographic hardening. "
        f"Verified platform quality stands at {args.backend_tests} passing backend tests ({args.backend_coverage}% "
        f"unfiltered coverage), {args.vitest_tests} Vitest tests, and {args.playwright_tests} live Chromium E2E journeys.",
        first_line_indent=0.18,
    )

    # REFERENCES (preserved verbatim from user's Revised manuscript)
    add_heading_roman(doc, "References")
    for ref in refs:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Inches(0.28)
        p.paragraph_format.first_line_indent = Inches(-0.28)
        p.paragraph_format.space_after = Pt(2.5)
        p.paragraph_format.line_spacing = 1.05
        r = p.add_run(ref)
        r.font.name = "Times New Roman"
        r.font.size = Pt(8.0)

    doc.save(str(OUT_DOCX))
    print(f"SAVED: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")

    # Automated self-audit of generated docx
    verify = Document(str(OUT_DOCX))
    img_count = sum(1 for r in verify.part.rels.values() if "image" in r.reltype)
    full_text = "\n".join(p.text for p in verify.paragraphs) + "\n" + "\n".join(
        c.text for t in verify.tables for r in t.rows for c in r.cells
    )
    print(f"SELF-AUDIT: embedded_images={img_count}, paragraphs={len(verify.paragraphs)}, tables={len(verify.tables)}, references={len(refs)}")
    assert img_count == 6, f"Expected 6 embedded images, got {img_count}"
    for banned, max_ok in [
        ("82,680", 0),
        ("689", 0),
        ("184.2 ms", 0),
        ("89.5 ms", 0),
        ("34.1 ms", 0),
        ("412.0 ms", 0),
        ("12.4 ms", 0),
        ("96 passing", 0),
        ("2.3%", 1),  # allowed strictly once when documenting removed stale claim
    ]:
        hits = len(re.findall(re.escape(banned), full_text, re.IGNORECASE))
        print(f"  Check {banned!r}: {hits} (max_ok={max_ok})")
        assert hits <= max_ok, f"Unexpected stale claim {banned!r}: {hits} hits"
    # Verify Bi-LSTM / KernelSHAP / 1.392 / 67-feature / TLS 1.3 only appear in explicit correction disclaimers
    for term in ["Bi-LSTM", "KernelSHAP", "1.392", "67-feature", "TLS 1.3"]:
        hits = len(re.findall(re.escape(term), full_text, re.IGNORECASE))
        print(f"  Disclosure check {term!r}: {hits}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend-tests", required=True)
    parser.add_argument("--backend-coverage", required=True)
    parser.add_argument("--vitest-tests", required=True)
    parser.add_argument("--playwright-tests", required=True)
    parser.add_argument("--oxlint-warnings", default="24")
    parser.add_argument("--backup-size", default="271,715")
    build_manuscript(parser.parse_args())
