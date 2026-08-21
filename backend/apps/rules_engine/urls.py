from rest_framework.routers import DefaultRouter

from .views import DecisionRecordViewSet, RuleRunViewSet, RuleSetVersionViewSet, RuleSetViewSet

router = DefaultRouter()
router.register("rule-sets", RuleSetViewSet, basename="ruleset")
router.register("rule-set-versions", RuleSetVersionViewSet, basename="rulesetversion")
router.register("runs", RuleRunViewSet, basename="rulerun")
router.register("decisions", DecisionRecordViewSet, basename="decisionrecord")

app_name = "rules_engine"
urlpatterns = router.urls
