"""
Independent Performance Benchmark Runner
Measures latency across 4 core healthcare operations:
1. Demand Forecasting Latency
2. TreeSHAP Explanation Latency
3. DSS Transfer Recommendation Latency
4. Full Inventory Expiry & Monitoring Sweep Latency
Records hardware, dataset size, iterations, mean, median, std, min, max.
"""

import os
import sys
import time
import statistics
import platform
import ctypes
import torch

base_dir = os.path.abspath('backend')
root_dir = os.path.dirname(base_dir)
sys.path.insert(0, base_dir)
sys.path.insert(0, root_dir)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

from django.test import Client
from django.db import connection
from common.models import BloodGroup, ComponentType, UrgencyLevel, UserRole
from hospitals.models import BloodBank, StorageUnit
from inventory.models import BloodComponentType
from inventory.services import InventoryService
from inventory.monitoring import InventoryMonitoringService
from blood_transfers.services import TransferService
from users.services import UserService
from analytics.services import DemandPredictionService
from ml.explainability.shap_explainer import BloodDemandShapExplainer

def get_ram_info():
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]
    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
    return stat.ullTotalPhys / (1024**3), stat.ullAvailPhys / (1024**3)

def run_benchmark():
    print("=" * 70)
    print("INDEPENDENT PERFORMANCE & LATENCY AUDIT BENCHMARK")
    print("=" * 70)

    # 1. Hardware & Environment Specifications
    total_ram, avail_ram = get_ram_info()
    with connection.cursor() as cursor:
        cursor.execute("SELECT version();")
        pg_ver = cursor.fetchone()[0]

    env_specs = {
        "OS": f"{platform.system()} {platform.release()} ({platform.version()})",
        "Architecture": platform.machine(),
        "Processor": platform.processor(),
        "CPU Cores (Logical)": os.cpu_count(),
        "Total Physical RAM": f"{total_ram:.2f} GB",
        "Available RAM": f"{avail_ram:.2f} GB",
        "Python Version": sys.version.split()[0],
        "PyTorch Version": torch.__version__,
        "PostgreSQL Version": pg_ver.split(",")[0],
    }

    print("\n--- ENVIRONMENT & HARDWARE AUDIT ---")
    for k, v in env_specs.items():
        print(f"  {k:22s}: {v}")

    # 2. Dataset Size
    data_path = "ml/data/processed/train_features.pt"
    dataset_info = {}
    if os.path.exists(data_path):
        train_data = torch.load(data_path, map_location="cpu", weights_only=False)
        dataset_info["Train sequences (X)"] = f"{train_data['X'].shape[0]:,} samples, sequence length {train_data['X'].shape[1]}, {train_data['X'].shape[2]} features"
        dataset_info["Train targets (y)"] = f"{train_data['y'].shape[0]:,} samples, {train_data['y'].shape[1]}-day horizon"
    else:
        dataset_info["Train tensor"] = "Not found at ml/data/processed/train_features.pt"

    print("\n--- DATASET PROFILE ---")
    for k, v in dataset_info.items():
        print(f"  {k:22s}: {v}")

    # 3. Setup Test Fixture for Benchmark
    bank = BloodBank.objects.filter(is_active=True).first()
    if not bank:
        bank = BloodBank.objects.create(
            name="Audit Benchmark Blood Bank",
            license_number="LIC-BENCH-001",
            contact_email="bench@bloodbank.org",
            contact_phone="+91-11-20000999",
            city="New Delhi",
            state="Delhi",
            postal_code="110001",
            latitude=28.6139,
            longitude=77.2090
        )
    
    comp_prbc = BloodComponentType.objects.filter(code=ComponentType.PACKED_RED_BLOOL_CELLS if hasattr(ComponentType, 'PACKED_RED_BLOOL_CELLS') else 'PRBC').first()
    if not comp_prbc:
        comp_prbc = BloodComponentType.objects.create(
            code="PRBC",
            name="Packed Red Blood Cells (PRBC)",
            shelf_life_days=42,
            storage_temp_min=2.0,
            storage_temp_max=6.0
        )

    # User for authenticated requests
    user = UserService.register_user(
        username=f"bench_admin_{int(time.time())}",
        email=f"bench_{int(time.time())}@bloodbank.org",
        password="Password123!",
        role=UserRole.BANK_ADMIN,
        blood_bank=bank
    )
    token = UserService.get_tokens_for_user(user)["access"]
    client = Client()
    auth_header = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    NUM_TRIALS = 20
    results = {}

    # Benchmark 1: Demand Prediction
    print(f"\n[Benchmarking 1/4] Demand Prediction API (7-day horizon, {NUM_TRIALS} iterations)...")
    pred_timings = []
    # Cold start
    t0 = time.perf_counter()
    r = client.get(f"/api/v1/analytics/demand-prediction/?blood_bank={bank.id}&horizon_days=7", **auth_header)
    cold_pred_ms = (time.perf_counter() - t0) * 1000.0
    pred_timings.append(cold_pred_ms)
    
    for _ in range(NUM_TRIALS - 1):
        t0 = time.perf_counter()
        r = client.get(f"/api/v1/analytics/demand-prediction/?blood_bank={bank.id}&horizon_days=7", **auth_header)
        pred_timings.append((time.perf_counter() - t0) * 1000.0)

    results["Demand Prediction"] = {
        "cold_ms": cold_pred_ms,
        "warm_mean_ms": statistics.mean(pred_timings[1:]),
        "median_ms": statistics.median(pred_timings),
        "std_ms": statistics.stdev(pred_timings),
        "min_ms": min(pred_timings),
        "max_ms": max(pred_timings),
        "target_sla": "< 500 ms",
        "compliant": statistics.mean(pred_timings) < 500.0
    }

    # Benchmark 2: TreeSHAP Explanation
    print(f"[Benchmarking 2/4] TreeSHAP Explanation API ({NUM_TRIALS} iterations)...")
    shap_timings = []
    t0 = time.perf_counter()
    r = client.get("/api/v1/analytics/explainability/individual/?blood_group=O%2B&blood_component=PRBC&horizon_day=1", **auth_header)
    cold_shap_ms = (time.perf_counter() - t0) * 1000.0
    shap_timings.append(cold_shap_ms)

    for _ in range(NUM_TRIALS - 1):
        t0 = time.perf_counter()
        r = client.get("/api/v1/analytics/explainability/individual/?blood_group=O%2B&blood_component=PRBC&horizon_day=1", **auth_header)
        shap_timings.append((time.perf_counter() - t0) * 1000.0)

    results["TreeSHAP Attribution"] = {
        "cold_ms": cold_shap_ms,
        "warm_mean_ms": statistics.mean(shap_timings[1:]),
        "median_ms": statistics.median(shap_timings),
        "std_ms": statistics.stdev(shap_timings),
        "min_ms": min(shap_timings),
        "max_ms": max(shap_timings),
        "target_sla": "< 250 ms",
        "compliant": statistics.mean(shap_timings) < 250.0
    }

    # Benchmark 3: DSS Transfer Recommendations
    print(f"[Benchmarking 3/4] DSS Transfer Recommendation Engine ({NUM_TRIALS} iterations)...")
    dss_timings = []
    t0 = time.perf_counter()
    recs = TransferService.generate_transfer_recommendations(
        requesting_bank=bank,
        blood_group=BloodGroup.O_NEGATIVE,
        component_type=comp_prbc,
        units_requested=5,
        urgency=UrgencyLevel.EMERGENCY_CODE_RED
    )
    cold_dss_ms = (time.perf_counter() - t0) * 1000.0
    dss_timings.append(cold_dss_ms)

    for _ in range(NUM_TRIALS - 1):
        t0 = time.perf_counter()
        recs = TransferService.generate_transfer_recommendations(
            requesting_bank=bank,
            blood_group=BloodGroup.O_NEGATIVE,
            component_type=comp_prbc,
            units_requested=5,
            urgency=UrgencyLevel.EMERGENCY_CODE_RED
        )
        dss_timings.append((time.perf_counter() - t0) * 1000.0)

    results["DSS Recommendations"] = {
        "cold_ms": cold_dss_ms,
        "warm_mean_ms": statistics.mean(dss_timings[1:]),
        "median_ms": statistics.median(dss_timings),
        "std_ms": statistics.stdev(dss_timings),
        "min_ms": min(dss_timings),
        "max_ms": max(dss_timings),
        "target_sla": "< 100 ms",
        "compliant": statistics.mean(dss_timings) < 100.0
    }

    # Benchmark 4: Expiry Sweep
    print(f"[Benchmarking 4/4] Inventory Expiry Sweep ({NUM_TRIALS} iterations)...")
    sweep_timings = []
    t0 = time.perf_counter()
    cnt = InventoryService.sweep_expired_units(blood_bank=bank)
    cold_sweep_ms = (time.perf_counter() - t0) * 1000.0
    sweep_timings.append(cold_sweep_ms)

    for _ in range(NUM_TRIALS - 1):
        t0 = time.perf_counter()
        cnt = InventoryService.sweep_expired_units(blood_bank=bank)
        sweep_timings.append((time.perf_counter() - t0) * 1000.0)

    results["Expiry Sweep"] = {
        "cold_ms": cold_sweep_ms,
        "warm_mean_ms": statistics.mean(sweep_timings[1:]),
        "median_ms": statistics.median(sweep_timings),
        "std_ms": statistics.stdev(sweep_timings),
        "min_ms": min(sweep_timings),
        "max_ms": max(sweep_timings),
        "target_sla": "< 1500 ms",
        "compliant": statistics.mean(sweep_timings) < 1500.0
    }

    # Print summary table
    print("\n" + "=" * 70)
    print("INDEPENDENT REPRODUCTION LATENCY RESULTS TABLE")
    print("=" * 70)
    print(f"{'Operation':24s} | {'Cold (ms)':9s} | {'Warm Mean':9s} | {'Median':8s} | {'Min-Max (ms)':13s} | {'Target SLA':10s} | {'Status'}")
    print("-" * 88)
    for op, data in results.items():
        min_max = f"{data['min_ms']:.1f}-{data['max_ms']:.1f}"
        status_str = "PASSED" if data['compliant'] else "FAILED"
        print(f"{op:24s} | {data['cold_ms']:9.2f} | {data['warm_mean_ms']:9.2f} | {data['median_ms']:8.2f} | {min_max:13s} | {data['target_sla']:10s} | {status_str}")
    print("=" * 70)

if __name__ == "__main__":
    run_benchmark()
