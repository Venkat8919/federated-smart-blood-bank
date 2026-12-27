"""
Phase 9 REST API Views:
- Non-IID data heterogeneity statistics & research partitioning
- Personalized federated model fine-tuning, persistence, and comparison
- Rare blood-group confidence & low-data warnings
"""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.fl_views import _caller_reference_bank_code
from analytics.models import MLModelVersion, PersonalizedModelRecord
from common.permissions import IsBankStaff, IsSystemAdmin, is_system_admin
from federated.data.partitioner import (
    BANK_IDS,
    PARTITION_MODES,
    compute_client_heterogeneity_stats,
    generate_partitioned_datasets,
)
from federated.personalization.personalizer import personalize_model_for_bank


def _serialize_personalized(rec: PersonalizedModelRecord) -> dict:
    return {
        "id": str(rec.id),
        "bank_id": rec.bank_id,
        "model_type": rec.model_type,
        "global_checkpoint_sha256": rec.global_checkpoint_sha256,
        "personalized_checkpoint_path": rec.personalized_checkpoint_path,
        "personalized_checkpoint_sha256": rec.personalized_checkpoint_sha256,
        "local_epochs": rec.local_epochs,
        "learning_rate": rec.learning_rate,
        "rare_group_weight": rec.rare_group_weight,
        "proximal_mu": rec.proximal_mu,
        "global_eval": rec.global_eval,
        "personalized_eval": rec.personalized_eval,
        "mae_improvement": rec.mae_improvement,
        "is_active": rec.is_active,
        "created_at": rec.created_at.isoformat(),
    }


class FederatedHeterogeneityView(APIView):
    permission_classes = [IsBankStaff]

    def get(self, request):
        data_dir = request.query_params.get("data_dir") or None
        stats = compute_client_heterogeneity_stats(base_dir=data_dir)
        return Response(stats)


class FederatedPartitionGenerateView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request):
        mode = str(request.data.get("mode") or "NATURAL_NON_IID").upper()
        seed = int(request.data.get("seed") or 42)
        alpha = float(request.data.get("alpha") or 0.5)
        if mode not in PARTITION_MODES:
            return Response(
                {"error": f"Unsupported mode '{mode}'. Valid: {list(PARTITION_MODES)}."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            meta = generate_partitioned_datasets(mode=mode, seed=seed, alpha=alpha)
            return Response(meta, status=status.HTTP_201_CREATED)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class PersonalizedModelsView(APIView):
    permission_classes = [IsBankStaff]

    def get(self, request):
        qs = PersonalizedModelRecord.objects.all()
        if not is_system_admin(request.user):
            bank_code = _caller_reference_bank_code(request.user)
            if bank_code:
                qs = qs.filter(bank_id=bank_code)
            else:
                return Response({"models": []})
        return Response({"models": [_serialize_personalized(r) for r in qs[:30]]})


class PersonalizedModelTrainView(APIView):
    permission_classes = [IsSystemAdmin]

    def post(self, request):
        bank_id = str(request.data.get("bank_id") or "").strip().upper()
        if bank_id not in BANK_IDS:
            return Response(
                {"error": f"Select a valid bank_id from {BANK_IDS}."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        model_type = str(request.data.get("model_type") or "lstm").lower()
        local_epochs = max(1, min(int(request.data.get("local_epochs") or 1), 10))
        lr = float(request.data.get("lr") or 3e-4)
        rare_group_weight = max(1.0, min(float(request.data.get("rare_group_weight") or 2.0), 10.0))
        proximal_mu = max(0.0, float(request.data.get("proximal_mu") or 0.01))
        max_batches = request.data.get("max_batches")
        max_batches = int(max_batches) if max_batches not in (None, "") else None
        global_ckpt = request.data.get("global_checkpoint_path") or None

        try:
            res = personalize_model_for_bank(
                bank_id=bank_id,
                global_checkpoint_path=global_ckpt,
                model_type=model_type,
                local_epochs=local_epochs,
                lr=lr,
                rare_group_weight=rare_group_weight,
                proximal_mu=proximal_mu,
                max_batches=max_batches,
            )
            global_mv = MLModelVersion.objects.filter(
                artifact_sha256=res["global_checkpoint_sha256"]
            ).first()
            PersonalizedModelRecord.objects.filter(
                bank_id=bank_id, model_type=model_type
            ).update(is_active=False)
            rec = PersonalizedModelRecord.objects.create(
                bank_id=bank_id,
                model_type=model_type,
                global_model_version=global_mv,
                global_checkpoint_sha256=res["global_checkpoint_sha256"],
                personalized_checkpoint_path=res["personalized_checkpoint_path"],
                personalized_checkpoint_sha256=res["personalized_checkpoint_sha256"],
                local_epochs=local_epochs,
                learning_rate=lr,
                rare_group_weight=rare_group_weight,
                proximal_mu=proximal_mu,
                global_eval=res["global_eval"],
                personalized_eval=res["personalized_eval"],
                mae_improvement=res["mae_improvement"],
                is_active=True,
                created_by=request.user,
            )
            return Response(_serialize_personalized(rec), status=status.HTTP_201_CREATED)
        except Exception as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
