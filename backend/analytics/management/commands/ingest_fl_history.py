"""
Management command to idempotently persist a Flower gRPC/simulation history JSON
file into PostgreSQL (FederatedExperimentRun, FederatedRoundRecord,
FederatedClientParticipation, MLModelVersion, ForecastEvaluationMetric).

Never fabricates metrics or modifies unrelated records.
"""

import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError

from analytics.fl_services import FederatedExperimentPersistenceService


class Command(BaseCommand):
    help = "Ingest a Flower FL history JSON artifact into PostgreSQL trace tables."

    def add_arguments(self, parser):
        parser.add_argument("history_json", type=str, help="Path to grpc_*_history.json")
        parser.add_argument("--experiment-name", type=str, default=None, help="Optional override experiment name")

    def handle(self, *args, **options):
        path = Path(options["history_json"]).resolve()
        if not path.exists():
            raise CommandError(f"History JSON not found: {path}")
        try:
            summary = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise CommandError(f"Invalid JSON in {path}: {exc}") from exc

        if options["experiment_name"]:
            summary["experiment_name"] = options["experiment_name"]

        exp = FederatedExperimentPersistenceService.persist_run_summary(summary)
        self.stdout.write(
            self.style.SUCCESS(
                f"Persisted FederatedExperimentRun '{exp.experiment_name}' "
                f"(id={exp.id}, rounds={exp.rounds.count()}, status={exp.status})"
            )
        )
