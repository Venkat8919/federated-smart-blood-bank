"""
Phase 8: Background Flower gRPC Server & Independent Client Process Orchestrator.

Launches genuine existing `federated/server/server.py` and
`federated/clients/client_runner.py` as separate OS subprocesses managed by a
dedicated daemon monitor thread so Django HTTP requests NEVER block.

Guarantees:
- Prevents duplicate running Flower server instances (process lock + DB PID check).
- Captures persistent server.log and per-bank client logs on disk.
- Parses real stdout round/eval/SecAgg progress lines and history JSON into PostgreSQL.
- Detects disconnected clients and unexpected process terminations honestly
  (failed/interrupted runs are NEVER marked COMPLETED).
- Supports graceful termination (stop) and checkpoint-based continuation (resume).
- Keeps manual PowerShell execution 100% intact.
"""

import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.db import close_old_connections, transaction

from analytics.fl_services import FederatedExperimentPersistenceService
from analytics.models import FederatedClientProcess, FederatedExperimentConfig

logger = logging.getLogger(__name__)
REPO_ROOT = Path(settings.BASE_DIR).resolve().parent
SERVER_SCRIPT = REPO_ROOT / "federated" / "server" / "server.py"
CLIENT_SCRIPT = REPO_ROOT / "federated" / "clients" / "client_runner.py"
RUNTIME_ROOT = REPO_ROOT / "federated" / "runtime" / "experiments"

KNOWN_BANKS = {
    "BB-METRO-01": "Metro Central Blood Bank (Level-1 Trauma)",
    "BB-HERITAGE-02": "Heritage Regional Blood Bank (Suburban)",
    "BB-APEX-03": "Apex Regional Transfusion Center (Surgical)",
}

ACTIVE_STATUSES = ("STARTING", "RUNNING", "STOPPING")

_ORCH_LOCK = threading.Lock()
_STOP_EVENTS: Dict[str, threading.Event] = {}
_MONITOR_THREADS: Dict[str, threading.Thread] = {}

_RE_SERVER_ROUND = re.compile(r"\[Server Round (\d+)\b")
_RE_SERVER_EVAL = re.compile(
    r"\[Server Eval \| Round (\d+)\]\s*Test Loss=([\d.nan-]+)\s*\|\s*MAE=([\d.nan-]+)\s*\|\s*RMSE=([\d.nan-]+)\s*\|\s*WAPE=([\d.nan-]+)%"
)
_RE_SECAGG_PHASE = re.compile(r"\[Server Round (\d+)\s*\|\s*SecAgg\]\s*(AGGREGATED|FAILED)")


def _python_executable() -> str:
    venv_py = REPO_ROOT / "venv" / "Scripts" / "python.exe"
    if venv_py.exists():
        return str(venv_py)
    return sys.executable


def _find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def _wait_for_port(host: str, port: int, stop_event: threading.Event, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if stop_event.is_set():
            return False
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex((host, port)) == 0:
                return True
        time.sleep(0.2)
    return False


def _is_pid_alive(pid: Optional[int]) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _tail_file(path: str, max_lines: int = 200) -> List[str]:
    if not path or not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        return lines[-max(1, min(max_lines, 1000)) :]
    except Exception:
        return []


def _terminate_process(proc: Optional[subprocess.Popen], grace_sec: float = 5.0) -> Optional[int]:
    if proc is None:
        return None
    if proc.poll() is not None:
        return proc.returncode
    try:
        proc.terminate()
        return proc.wait(timeout=grace_sec)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
            return proc.wait(timeout=3.0)
        except Exception:
            return proc.poll()
    except Exception:
        return proc.poll()


class FlowerProcessOrchestrator:
    """Manages lifecycle, logs, and monitoring of Flower server & client OS processes."""

    @staticmethod
    def _has_active_experiment() -> Optional[FederatedExperimentConfig]:
        active = (
            FederatedExperimentConfig.objects.filter(status__in=ACTIVE_STATUSES)
            .order_by("-started_at")
            .first()
        )
        if active is None:
            return None
        # Reconcile stale DB row if the server PID is no longer alive and no thread monitors it
        thread = _MONITOR_THREADS.get(str(active.id))
        if (thread is None or not thread.is_alive()) and not _is_pid_alive(active.server_pid):
            active.status = "INTERRUPTED"
            active.completed_at = datetime.now(timezone.utc)
            active.last_error = active.last_error or "Server process is no longer running."
            active.save(update_fields=["status", "completed_at", "last_error", "updated_at"])
            return None
        return active

    @classmethod
    def start_experiment(cls, exp_id: str, resume_from: Optional[str] = None) -> FederatedExperimentConfig:
        with _ORCH_LOCK:
            exp = FederatedExperimentConfig.objects.get(pk=exp_id)
            if exp.status in ACTIVE_STATUSES:
                raise RuntimeError(f"Experiment '{exp.name}' is already {exp.status}.")

            running = cls._has_active_experiment()
            if running is not None and running.id != exp.id:
                raise RuntimeError(
                    f"Another federated experiment ('{running.name}', status={running.status}, "
                    f"PID={running.server_pid}) is already active. Stop it before starting a new server."
                )

            selected = [str(b) for b in (exp.selected_banks or []) if str(b) in KNOWN_BANKS]
            if len(selected) < 2:
                raise ValueError("Select at least 2 supported blood banks (BB-METRO-01, BB-HERITAGE-02, BB-APEX-03).")
            min_clients = max(2, min(int(exp.min_clients), len(selected)))
            use_secagg = exp.aggregation_mode == "BONAWITZ_SECAGG"
            threshold = max(2, min(int(exp.secagg_threshold or min_clients), len(selected)))

            ckpt_resume = (resume_from or exp.resume_from_checkpoint or "").strip()
            if ckpt_resume and not os.path.exists(ckpt_resume):
                raise ValueError(f"Resume checkpoint not found: {ckpt_resume}")

            exp_dir = RUNTIME_ROOT / str(exp.id)
            out_dir = exp_dir / "output"
            exp_dir.mkdir(parents=True, exist_ok=True)
            out_dir.mkdir(parents=True, exist_ok=True)

            host = exp.server_host or "127.0.0.1"
            port = int(exp.server_port) if exp.server_port else _find_free_port(host)
            server_log = str(exp_dir / "server.log")
            hist_json = str(out_dir / f"grpc_{exp.model_type}_history.json")

            with transaction.atomic():
                exp.status = "STARTING"
                exp.current_round = 0
                exp.server_pid = None
                exp.server_port = port
                exp.min_clients = min_clients
                exp.secagg_threshold = threshold
                exp.started_at = datetime.now(timezone.utc)
                exp.completed_at = None
                exp.last_error = ""
                exp.log_dir = str(exp_dir)
                exp.output_dir = str(out_dir)
                exp.history_json_path = hist_json
                exp.server_log_path = server_log
                if ckpt_resume:
                    exp.resume_from_checkpoint = ckpt_resume
                exp.live_metrics = {"stage": "starting_server", "secagg_enabled": use_secagg}
                exp.save()

                exp.client_processes.all().delete()
                for bank_id in selected:
                    FederatedClientProcess.objects.create(
                        experiment=exp,
                        bank_id=bank_id,
                        bank_name=KNOWN_BANKS.get(bank_id, bank_id),
                        status="PENDING",
                        log_path=str(exp_dir / f"{bank_id}.log"),
                    )

            stop_event = threading.Event()
            _STOP_EVENTS[str(exp.id)] = stop_event
            monitor = threading.Thread(
                target=cls._run_and_monitor,
                args=(str(exp.id), host, port, selected, min_clients, use_secagg, threshold, ckpt_resume, stop_event),
                daemon=True,
                name=f"fl-orch-{str(exp.id)[:8]}",
            )
            _MONITOR_THREADS[str(exp.id)] = monitor
            monitor.start()
            return exp

    @classmethod
    def stop_experiment(cls, exp_id: str) -> FederatedExperimentConfig:
        with _ORCH_LOCK:
            exp = FederatedExperimentConfig.objects.get(pk=exp_id)
            if exp.status not in ACTIVE_STATUSES:
                return exp
            exp.status = "STOPPING"
            exp.save(update_fields=["status", "updated_at"])
            ev = _STOP_EVENTS.get(str(exp.id))
            if ev is not None:
                ev.set()
            elif _is_pid_alive(exp.server_pid):
                try:
                    os.kill(exp.server_pid, 15)
                except OSError:
                    pass
                exp.status = "STOPPED"
                exp.completed_at = datetime.now(timezone.utc)
                exp.save(update_fields=["status", "completed_at", "updated_at"])
            return exp

    @classmethod
    def _parse_server_progress(cls, server_log_path: str) -> Dict[str, Any]:
        lines = _tail_file(server_log_path, max_lines=300)
        cur_round = 0
        last_eval: Dict[str, Any] = {}
        secagg_state = ""
        for line in lines:
            mr = _RE_SERVER_ROUND.search(line)
            if mr:
                cur_round = max(cur_round, int(mr.group(1)))
            me = _RE_SERVER_EVAL.search(line)
            if me:
                cur_round = max(cur_round, int(me.group(1)))
                last_eval = {
                    "round": int(me.group(1)),
                    "test_loss": me.group(2),
                    "test_mae": me.group(3),
                    "test_rmse": me.group(4),
                    "test_wape": me.group(5),
                }
            ms = _RE_SECAGG_PHASE.search(line)
            if ms:
                secagg_state = f"Round {ms.group(1)}: {ms.group(2)}"
        return {
            "current_round": cur_round,
            "last_eval": last_eval,
            "secagg_stage": secagg_state,
            "recent_lines": lines[-15:],
        }

    @classmethod
    def _run_and_monitor(
        cls,
        exp_id: str,
        host: str,
        port: int,
        selected_banks: List[str],
        min_clients: int,
        use_secagg: bool,
        threshold: int,
        resume_from: str,
        stop_event: threading.Event,
    ) -> None:
        close_old_connections()
        py_exe = _python_executable()
        server_proc: Optional[subprocess.Popen] = None
        client_procs: Dict[str, subprocess.Popen] = {}
        log_handles: List[Any] = []
        addr = f"{host}:{port}"

        try:
            exp = FederatedExperimentConfig.objects.get(pk=exp_id)
            extra = exp.extra_params or {}
            max_batches = extra.get("max_batches")
            proximal_mu = float(extra.get("proximal_mu", 0.0) or 0.0)
            rare_group_weight = float(extra.get("rare_group_weight", 1.0) or 1.0)
            data_dir = extra.get("data_dir")

            srv_cmd = [
                py_exe, "-u", str(SERVER_SCRIPT),
                "--address", addr,
                "--rounds", str(exp.num_rounds),
                "--model", exp.model_type,
                "--clients", str(min_clients),
                "--min-available-clients", str(len(selected_banks)),
                "--local-epochs", str(exp.local_epochs),
                "--lr", str(exp.learning_rate),
                "--seed", str(exp.random_seed),
                "--round-timeout", str(exp.round_timeout),
                "--output-dir", exp.output_dir,
                "--experiment-name", f"{exp.name}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
            ]
            if proximal_mu > 0.0:
                srv_cmd.extend(["--proximal-mu", str(proximal_mu)])
            if rare_group_weight > 1.0:
                srv_cmd.extend(["--rare-group-weight", str(rare_group_weight)])
            if use_secagg:
                srv_cmd.extend(["--secure-agg", "--secagg-threshold", str(threshold)])
            if resume_from:
                srv_cmd.extend(["--resume-from", resume_from])

            srv_log_f = open(exp.server_log_path, "w", encoding="utf-8", buffering=1)
            log_handles.append(srv_log_f)
            server_proc = subprocess.Popen(
                srv_cmd,
                cwd=str(REPO_ROOT),
                stdout=srv_log_f,
                stderr=subprocess.STDOUT,
                text=True,
            )
            exp.server_pid = server_proc.pid
            exp.save(update_fields=["server_pid", "updated_at"])

            ready = _wait_for_port(host, port, stop_event, timeout=35.0)
            if stop_event.is_set():
                raise InterruptedError("Stopped during server startup.")
            if not ready or server_proc.poll() is not None:
                raise RuntimeError(f"Flower server failed to bind {addr} (exit={server_proc.poll()}).")

            exp.status = "RUNNING"
            exp.live_metrics = {"stage": "spawning_clients", "server_address": addr, "secagg_enabled": use_secagg}
            exp.save(update_fields=["status", "live_metrics", "updated_at"])

            # Spawn independent client OS processes
            for bank_id in selected_banks:
                if stop_event.is_set():
                    break
                c_rec = FederatedClientProcess.objects.get(experiment=exp, bank_id=bank_id)
                c_cmd = [
                    py_exe, "-u", str(CLIENT_SCRIPT),
                    "--bank-id", bank_id,
                    "--server", addr,
                    "--model", exp.model_type,
                    "--local-epochs", str(exp.local_epochs),
                    "--lr", str(exp.learning_rate),
                    "--seed", str(exp.random_seed),
                ]
                if max_batches is not None:
                    c_cmd.extend(["--max-batches", str(int(max_batches))])
                if proximal_mu > 0.0:
                    c_cmd.extend(["--proximal-mu", str(proximal_mu)])
                if rare_group_weight > 1.0:
                    c_cmd.extend(["--rare-group-weight", str(rare_group_weight)])
                if data_dir:
                    c_cmd.extend(["--data-dir", str(data_dir)])
                if use_secagg:
                    c_cmd.append("--secure-agg")
                cf = open(c_rec.log_path, "w", encoding="utf-8", buffering=1)
                log_handles.append(cf)
                cp = subprocess.Popen(
                    c_cmd,
                    cwd=str(REPO_ROOT),
                    stdout=cf,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                client_procs[bank_id] = cp
                c_rec.pid = cp.pid
                c_rec.status = "CONNECTED"
                c_rec.started_at = datetime.now(timezone.utc)
                c_rec.save(update_fields=["pid", "status", "started_at", "updated_at"])

            # Live monitoring loop
            while True:
                if stop_event.is_set():
                    raise InterruptedError("Experiment stopped by administrator.")

                srv_rc = server_proc.poll()
                for bank_id, cp in client_procs.items():
                    c_rc = cp.poll()
                    c_rec = FederatedClientProcess.objects.get(experiment=exp, bank_id=bank_id)
                    if c_rc is None:
                        tail = _tail_file(c_rec.log_path, max_lines=5)
                        new_status = "TRAINING" if any("fit" in l.lower() or "mask" in l.lower() for l in tail) else "CONNECTED"
                        last_msg = tail[-1][:250] if tail else ""
                        if c_rec.status != new_status or c_rec.last_message != last_msg:
                            c_rec.status = new_status
                            c_rec.last_message = last_msg
                            c_rec.save(update_fields=["status", "last_message", "updated_at"])
                    elif c_rec.exit_code is None:
                        c_rec.exit_code = c_rc
                        c_rec.finished_at = datetime.now(timezone.utc)
                        c_rec.status = "COMPLETED" if c_rc == 0 else ("DISCONNECTED" if srv_rc is None else "FAILED")
                        tail = _tail_file(c_rec.log_path, max_lines=3)
                        c_rec.last_message = tail[-1][:250] if tail else f"Exited with code {c_rc}"
                        c_rec.save(update_fields=["exit_code", "finished_at", "status", "last_message", "updated_at"])

                prog = cls._parse_server_progress(exp.server_log_path)
                exp.current_round = prog["current_round"]
                exp.live_metrics = {
                    "stage": "training" if srv_rc is None else "finalizing",
                    "server_address": addr,
                    "secagg_enabled": use_secagg,
                    "last_eval": prog["last_eval"],
                    "secagg_stage": prog["secagg_stage"],
                }
                exp.save(update_fields=["current_round", "live_metrics", "updated_at"])

                if srv_rc is not None:
                    break
                time.sleep(1.5)

            # Give clients a brief window to finish cleanly after server exits
            for bank_id, cp in client_procs.items():
                if cp.poll() is None:
                    _terminate_process(cp, grace_sec=3.0)
                c_rec = FederatedClientProcess.objects.get(experiment=exp, bank_id=bank_id)
                if c_rec.exit_code is None:
                    c_rec.exit_code = cp.poll()
                    c_rec.finished_at = datetime.now(timezone.utc)
                    c_rec.status = "COMPLETED" if c_rec.exit_code == 0 else "FAILED"
                    c_rec.save(update_fields=["exit_code", "finished_at", "status", "updated_at"])

            # Persist genuine Flower history JSON into PostgreSQL!
            exp.refresh_from_db()
            if server_proc.returncode == 0 and os.path.exists(exp.history_json_path):
                summary = json.loads(Path(exp.history_json_path).read_text(encoding="utf-8"))
                persisted = FederatedExperimentPersistenceService.persist_run_summary(summary)
                exp.experiment_run = persisted
                exp.current_round = int(summary.get("completed_rounds") or exp.current_round)
                completed_ok = exp.current_round >= exp.num_rounds and (
                    not use_secagg or summary.get("secure_aggregation", {}).get("failed_rounds", 0) == 0
                )
                exp.status = "COMPLETED" if completed_ok else "FAILED"
                if not completed_ok:
                    exp.last_error = f"Completed {exp.current_round}/{exp.num_rounds} rounds."
                exp.live_metrics = {
                    "stage": "done",
                    "server_address": addr,
                    "secagg_enabled": use_secagg,
                    "secagg_status": summary.get("secure_aggregation", {}).get("status"),
                    "final_metrics": summary.get("final_metrics"),
                    "total_communication_mb": summary.get("total_communication_mb"),
                }
            else:
                exp.status = "FAILED"
                exp.last_error = f"Flower server exited with code {server_proc.returncode}."
            exp.completed_at = datetime.now(timezone.utc)
            exp.save()

        except InterruptedError as exc:
            for bank_id, cp in client_procs.items():
                rc = _terminate_process(cp, grace_sec=3.0)
                FederatedClientProcess.objects.filter(experiment_id=exp_id, bank_id=bank_id).update(
                    status="STOPPED", exit_code=rc, finished_at=datetime.now(timezone.utc)
                )
            _terminate_process(server_proc, grace_sec=5.0)
            FederatedExperimentConfig.objects.filter(pk=exp_id).update(
                status="STOPPED",
                completed_at=datetime.now(timezone.utc),
                last_error=str(exc),
            )
        except Exception as exc:
            logger.exception("FL orchestrator failure for %s", exp_id)
            for bank_id, cp in client_procs.items():
                rc = _terminate_process(cp, grace_sec=2.0)
                FederatedClientProcess.objects.filter(experiment_id=exp_id, bank_id=bank_id).update(
                    status="FAILED", exit_code=rc, finished_at=datetime.now(timezone.utc)
                )
            _terminate_process(server_proc, grace_sec=3.0)
            FederatedExperimentConfig.objects.filter(pk=exp_id).update(
                status="FAILED",
                completed_at=datetime.now(timezone.utc),
                last_error=str(exc)[:1000],
            )
        finally:
            for fh in log_handles:
                try:
                    fh.close()
                except Exception:
                    pass
            with _ORCH_LOCK:
                _STOP_EVENTS.pop(exp_id, None)
                _MONITOR_THREADS.pop(exp_id, None)
            close_old_connections()

    @classmethod
    def get_live_snapshot(cls, exp: FederatedExperimentConfig, caller_bank_code: Optional[str] = None, is_admin: bool = False) -> Dict[str, Any]:
        clients = []
        for cp in exp.client_processes.all():
            if not is_admin and caller_bank_code and cp.bank_id != caller_bank_code:
                # Bank staff only see minimal participation status for other banks
                clients.append({
                    "bank_id": cp.bank_id,
                    "bank_name": cp.bank_name,
                    "status": cp.status,
                    "restricted": True,
                })
            else:
                clients.append({
                    "bank_id": cp.bank_id,
                    "bank_name": cp.bank_name,
                    "pid": cp.pid,
                    "status": cp.status,
                    "exit_code": cp.exit_code,
                    "last_message": cp.last_message,
                    "started_at": cp.started_at.isoformat() if cp.started_at else None,
                    "finished_at": cp.finished_at.isoformat() if cp.finished_at else None,
                    "restricted": False,
                })

        prog = cls._parse_server_progress(exp.server_log_path) if exp.server_log_path else {}
        secagg_summary = None
        if exp.history_json_path and os.path.exists(exp.history_json_path):
            try:
                h = json.loads(Path(exp.history_json_path).read_text(encoding="utf-8"))
                secagg_summary = h.get("secure_aggregation")
            except Exception:
                pass

        return {
            "id": str(exp.id),
            "name": exp.name,
            "status": exp.status,
            "model_type": exp.model_type,
            "aggregation_mode": exp.aggregation_mode,
            "secagg_threshold": exp.secagg_threshold,
            "current_round": exp.current_round,
            "num_rounds": exp.num_rounds,
            "server_pid": exp.server_pid if is_admin else None,
            "server_port": exp.server_port if is_admin else None,
            "started_at": exp.started_at.isoformat() if exp.started_at else None,
            "completed_at": exp.completed_at.isoformat() if exp.completed_at else None,
            "last_error": exp.last_error,
            "live_metrics": exp.live_metrics,
            "secure_aggregation": secagg_summary,
            "recent_server_lines": prog.get("recent_lines", []) if is_admin else [],
            "clients": clients,
        }

    @staticmethod
    def get_logs(exp: FederatedExperimentConfig, target: str = "server", tail: int = 200) -> List[str]:
        if target == "server":
            return _tail_file(exp.server_log_path, max_lines=tail)
        cp = exp.client_processes.filter(bank_id=target).first()
        if cp is None:
            raise FileNotFoundError(f"No client log found for '{target}' in experiment '{exp.name}'.")
        return _tail_file(cp.log_path, max_lines=tail)
