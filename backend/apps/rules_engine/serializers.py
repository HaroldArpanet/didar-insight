from rest_framework import serializers

from .models import DecisionRecord, RuleRun, RuleRunNodeLog, RuleSet, RuleSetVersion


class RuleSetVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RuleSetVersion
        fields = [
            "id", "rule_set", "version_number", "graph_definition", "authored_by", "model_used",
            "status", "validation_report", "approved_by_username", "approved_at", "created_at",
        ]
        read_only_fields = fields


class RuleSetSerializer(serializers.ModelSerializer):
    latest_version = serializers.SerializerMethodField()

    class Meta:
        model = RuleSet
        fields = ["id", "name", "description", "created_by_username", "is_active", "created_at", "latest_version"]
        read_only_fields = fields

    def get_latest_version(self, obj):
        v = obj.versions.order_by("-version_number").first()
        return RuleSetVersionSerializer(v).data if v else None


class RuleRunSerializer(serializers.ModelSerializer):
    rule_set_name = serializers.CharField(source="rule_set_version.rule_set.name", read_only=True)

    class Meta:
        model = RuleRun
        fields = [
            "id", "rule_set_version", "rule_set_name", "status", "triggered_by_username",
            "customers_total", "customers_processed", "summary", "error_detail",
            "started_at", "finished_at", "created_at",
        ]
        read_only_fields = fields


class DecisionRecordSerializer(serializers.ModelSerializer):
    customer_source_id = serializers.CharField(source="customer.source_id", read_only=True)

    class Meta:
        model = DecisionRecord
        fields = [
            "id", "run", "customer", "customer_source_id", "category", "scores",
            "recommendation_fa", "explanation_fa", "reasoning_trace", "evidence_refs",
            "is_low_confidence", "created_at",
        ]
        read_only_fields = fields


class RuleRunNodeLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = RuleRunNodeLog
        fields = [
            "id", "run", "customer", "node_id", "node_type", "input_snapshot", "output_snapshot",
            "llm_prompt", "llm_response", "status", "error_detail", "started_at", "finished_at", "duration_ms",
        ]
        read_only_fields = fields
