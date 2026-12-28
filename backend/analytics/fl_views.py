"""
Phase 8: Federated Learning Experiment Management, Live Monitoring, Log Streaming,
Comparison, and Model Activation REST API Views.
"""

from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.fl_orchestrator import (
    ACTIVE_STATUSES,
    FlowerProcessOrchestrator,
    KNOWN_BANKS,
)
from analytics.fl_services import FederatedModelLifecycleService
from analytics.models import FederatedBankIdentity, FederatedExperimentConfig
from analytics.serializers import FederatedExperimentConfigSerializer
from common.permissions import IsBankStaff, IsSystemAdmin, is_system_admin

# Explicit BloodBank.license_number -> Federated Learning client identity mapping.
# Replaces fragile substring matching while preserving zero-migration compatibility.
EXPLICIT_LICENSE_TO_FL_CLIENT = {
    "BB-METRO-01": "BB-METRO-01",
    "LIC-DEMO-BB-METRO-01": "BB-METRO-01",
    "LIC-METRO-001": "BB-METRO-01",
    "BB-HERITAGE-02": "BB-HERITAGE-02",
    "LIC-DEMO-BB-HERITAGE-02": "BB-HERITAGE-02",
    "LIC-HERITAGE-002": "BB-HERITAGE-02",
    "BB-APEX-03": "BB-APEX-03",
    "LIC-DEMO-BB-APEX-03": "BB-APEX-03",
    "LIC-APEX-001": "BB-APEX-03",
    "LIC-DEMO-BB-DECCAN-04": "BB-DECCAN-04",
    "LIC-DEMO-BB-COASTAL-05": "BB-COASTAL-05",
}


def _caller_reference_bank_code(user) -> str | None:
    bb = getattr(user, "blood_bank", None)
    if not bb:
        return None
    lic = str(bb.license_number or "").strip().upper()
    if not lic:
        return None
    mapped = EXPLICIT_LICENSE_TO_FL_CLIENT.get(lic)
    if mapped:
        return mapped
    return (
        FederatedBankIdentity.objects.filter(federated_bank_id__iexact=lic)
        .values_list("federated_bank_id", flat=True)
        .first()
    )


class FederatedExperimentConfigViewSet(viewsets.ModelViewSet):
    """
    CRUD for managed Flower FL experiment configurations.
    - SYSTEM_ADMIN: full create/edit/delete across all experiments.
    - BANK_STAFF: read-only access to experiment summaries.
    """
    queryset = FederatedExperimentConfig.objects.prefetch_related("client_processes").select_related("experiment_run", "created_by")
    serializer_class = FederatedExperimentConfigSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsSystemAdmin()]
        return [IsBankStaff()]

    def perform_create(self, serializer):
        banks = serializer.validated_data.get("selected_banks") or list(KNOWN_BANKS.keys())
        valid_banks = [str(b) for b in banks if str(b) in KNOWN_BANKS]
        if len(valid_banks) < 2:
            raise ValueError("Select at least 2 valid blood banks.")
        min_c = max(2, min(int(serializer.validated_data.get("min_clients", 2)), len(valid_banks)))
        thresh = max(2, min(int(serializer.validated_data.get("secagg_threshold", min_c)), len(valid_banks)))
        serializer.save(
            selected_banks=valid_banks,
            min_clients=min_c,
            secagg_threshold=thresh,
            created_by=self.request.user,
        )

    def perform_update(self, serializer):
        if serializer.instance.status in ACTIVE_STATUSES:
            raise PermissionDenied("Cannot edit an experiment while it is running.")
        serializer.save()

    def perform_destroy(self, instance):
        if instance.status in ACTIVE_STATUSES:
            raise PermissionDenied("Stop the experiment before deleting it.")
        instance.delete()

    def create(self, request, *args, **kwargs):
        try:
            return super().create(request, *args, **kwargs)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class FederatedExperimentStartView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request, pk):
        resume_from = request.data.get("resume_from")
        try:
            exp = FlowerProcessOrchestrator.start_experiment(str(pk), resume_from=resume_from)
            return Response(
                FederatedExperimentConfigSerializer(exp).data,
                status=status.HTTP_202_ACCEPTED,
            )
        except FederatedExperimentConfig.DoesNotExist:
            return Response({"error": "Experiment not found."}, status=status.HTTP_404_NOT_FOUND)
        except RuntimeError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_409_CONFLICT)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class FederatedExperimentStopView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request, pk):
        try:
            exp = FlowerProcessOrchestrator.stop_experiment(str(pk))
            return Response(FederatedExperimentConfigSerializer(exp).data)
        except FederatedExperimentConfig.DoesNotExist:
            return Response({"error": "Experiment not found."}, status=status.HTTP_404_NOT_FOUND)


class FederatedExperimentResumeView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request, pk):
        try:
            exp = FederatedExperimentConfig.objects.get(pk=pk)
            checkpoint_path = request.data.get("checkpoint_path") or exp.resume_from_checkpoint
            if not checkpoint_path:
                # Default to active global checkpoint if available
                lc = FederatedModelLifecycleService.get_lifecycle_overview()
                checkpoint_path = lc.get("active_checkpoint_path") or ""
            if not checkpoint_path:
                return Response(
                    {"error": "No verified checkpoint available to resume from."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            exp = FlowerProcessOrchestrator.start_experiment(str(pk), resume_from=checkpoint_path)
            return Response(FederatedExperimentConfigSerializer(exp).data, status=status.HTTP_202_ACCEPTED)
        except FederatedExperimentConfig.DoesNotExist:
            return Response({"error": "Experiment not found."}, status=status.HTTP_404_NOT_FOUND)
        except RuntimeError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_409_CONFLICT)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class FederatedExperimentLiveView(APIView):
    permission_classes = [IsBankStaff]

    def get(self, request, pk):
        try:
            exp = FederatedExperimentConfig.objects.prefetch_related("client_processes").get(pk=pk)
        except FederatedExperimentConfig.DoesNotExist:
            return Response({"error": "Experiment not found."}, status=status.HTTP_404_NOT_FOUND)
        admin = is_system_admin(request.user)
        bank_code = _caller_reference_bank_code(request.user)
        return Response(FlowerProcessOrchestrator.get_live_snapshot(exp, caller_bank_code=bank_code, is_admin=admin))


class FederatedExperimentLogsView(APIView):
    permission_classes = [IsBankStaff]

    def get(self, request, pk):
        try:
            exp = FederatedExperimentConfig.objects.prefetch_related("client_processes").get(pk=pk)
        except FederatedExperimentConfig.DoesNotExist:
            return Response({"error": "Experiment not found."}, status=status.HTTP_404_NOT_FOUND)
        target = str(request.query_params.get("target") or "server")
        tail = int(request.query_params.get("tail") or 200)
        admin = is_system_admin(request.user)
        if not admin:
            bank_code = _caller_reference_bank_code(request.user)
            if target == "server" or (bank_code and target != bank_code):
                raise PermissionDenied("Bank staff may only inspect their own bank's client logs.")
            if not bank_code:
                raise PermissionDenied("No reference bank linked to this account.")
        try:
            lines = FlowerProcessOrchestrator.get_logs(exp, target=target, tail=tail)
            return Response({"experiment_id": str(exp.id), "target": target, "lines": lines})
        except FileNotFoundError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)


class FederatedExperimentCompareView(APIView):
    permission_classes = [IsBankStaff]

    def get(self, request):
        raw_ids = str(request.query_params.get("ids") or "").strip()
        if not raw_ids:
            exps = FederatedExperimentConfig.objects.select_related("experiment_run").order_by("-created_at")[:5]
        else:
            id_list = [i.strip() for i in raw_ids.split(",") if i.strip()]
            exps = FederatedExperimentConfig.objects.select_related("experiment_run").filter(id__in=id_list)
        return Response({
            "experiments": [
                {
                    "id": str(e.id),
                    "name": e.name,
                    "model_type": e.model_type,
                    "aggregation_mode": e.aggregation_mode,
                    "num_rounds": e.num_rounds,
                    "current_round": e.current_round,
                    "local_epochs": e.local_epochs,
                    "selected_banks": e.selected_banks,
                    "min_clients": e.min_clients,
                    "secagg_threshold": e.secagg_threshold,
                    "status": e.status,
                    "final_metrics": e.experiment_run.final_metrics if e.experiment_run else e.live_metrics.get("final_metrics"),
                    "total_communication_mb": (
                        round(e.experiment_run.total_communication_bytes / (1024 * 1024), 4)
                        if e.experiment_run
                        else e.live_metrics.get("total_communication_mb")
                    ),
                    "total_duration_seconds": e.experiment_run.total_duration_seconds if e.experiment_run else None,
                }
                for e in exps
            ]
        })


class FederatedModelActivateView(APIView):
    """Admin-only activation of an existing verified federated model checkpoint."""
    permission_classes = [IsSystemAdmin]

    def post(self, request):
        target = request.data.get("target") or request.data.get("version") or request.data.get("sha256")
        model_type = str(request.data.get("model_type") or "lstm").lower()
        if not target:
            return Response({"error": "Missing 'target' checkpoint filename or SHA-256 prefix."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            res = FederatedModelLifecycleService.rollback_to_checkpoint(str(target), model_type=model_type)
            res["status"] = "ACTIVATED"
            return Response(res)
        except FileNotFoundError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
