from rest_framework import serializers

from .models import Pipeline, PipelineRun, PipelineRunStep, PipelineVersion


class PipelineVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PipelineVersion
        fields = [
            "id", "pipeline", "version_number", "schema_fingerprint", "authored_by", "model_used",
            "status", "validation_report", "repair_attempt_count", "parent_version",
            "approved_by_username", "approved_at", "created_at",
        ]
        read_only_fields = fields


class PipelineVersionDetailSerializer(PipelineVersionSerializer):
    class Meta(PipelineVersionSerializer.Meta):
        fields = PipelineVersionSerializer.Meta.fields + ["code", "prompt_used"]


class PipelineSerializer(serializers.ModelSerializer):
    latest_version = serializers.SerializerMethodField()

    class Meta:
        model = Pipeline
        fields = ["id", "name", "target_domain", "created_by_username", "is_active", "created_at", "latest_version"]
        read_only_fields = fields

    def get_latest_version(self, obj):
        v = obj.versions.order_by("-version_number").first()
        return PipelineVersionSerializer(v).data if v else None


class PipelineRunStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = PipelineRunStep
        fields = [
            "id", "step_index", "step_name", "plain_language_narration_fa", "technical_log",
            "status", "started_at", "finished_at", "duration_ms",
        ]
        read_only_fields = fields


class PipelineRunSerializer(serializers.ModelSerializer):
    steps = PipelineRunStepSerializer(many=True, read_only=True)
    pipeline_name = serializers.CharField(source="pipeline_version.pipeline.name", read_only=True)

    class Meta:
        model = PipelineRun
        fields = [
            "id", "pipeline_version", "pipeline_name", "status", "triggered_by_username", "input_file_name",
            "schema_matched", "auto_repaired", "row_count_in", "row_count_out", "flagged_identity_row_count",
            "summary", "error_detail", "started_at", "finished_at", "created_at", "steps",
        ]
        read_only_fields = fields
