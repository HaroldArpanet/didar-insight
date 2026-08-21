import React, { useEffect, useState } from "react";
import { Card, EmptyState, StatusPill } from "../../design-system/primitives";
import { api } from "../../lib/api";

const NODE_TYPE_COLOR = {
  input: "var(--color-accent)",
  calculation: "var(--color-text-secondary)",
  decision: "var(--color-brand)",
  output: "var(--color-success)",
};

export default function RuleEngineFlowPage() {
  const [ruleSets, setRuleSets] = useState([]);
  const [runs, setRuns] = useState([]);
  const [selectedRun, setSelectedRun] = useState(null);

  useEffect(() => {
    api.get("/rules-engine/rule-sets/").then((d) => setRuleSets(d.results || d));
    api.get("/rules-engine/runs/").then((d) => setRuns(d.results || d));
  }, []);

  const graph = ruleSets[0]?.latest_version?.graph_definition;

  return (
    <div>
      <h1 style={{ fontSize: 22, marginBottom: 4 }}>موتور تصمیم</h1>
      <p style={{ color: "var(--color-text-muted)", marginBottom: "var(--space-5)", fontSize: 14 }}>
        نمای گراف قوانین تصمیم — داده پاک‌سازی‌شده وارد می‌شود، محاسبات قطعی روی آن اجرا می‌شود، سپس
        هوش مصنوعی فقط اعداد را توضیح می‌دهد.
      </p>

      {graph ? (
        <Card style={{ marginBottom: "var(--space-5)", overflowX: "auto" }}>
          <FlowGraph graph={graph} />
        </Card>
      ) : (
        <EmptyState title="هنوز قانون تصمیمی تعریف نشده" />
      )}

      <h2 style={{ fontSize: 16, marginBottom: "var(--space-3)" }}>اجراهای اخیر</h2>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {runs.map((run) => (
          <Card key={run.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "var(--space-4)" }}>
            <div>
              <div style={{ fontWeight: 600, fontSize: 14 }}>{run.rule_set_name}</div>
              <div style={{ fontSize: 12, color: "var(--color-text-muted)" }}>
                {run.customers_processed} / {run.customers_total} مشتری — {new Date(run.created_at).toLocaleString("fa-IR")}
              </div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
              {run.summary?.category_counts && (
                <div style={{ display: "flex", gap: 10, fontSize: 12 }}>
                  {Object.entries(run.summary.category_counts).map(([k, v]) => (
                    <span key={k}>{k}: <strong>{v}</strong></span>
                  ))}
                </div>
              )}
              <StatusPill status={run.status} />
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

function FlowGraph({ graph }) {
  const columns = { input: [], calculation: [], decision: [], output: [] };
  graph.nodes.forEach((n) => columns[n.type]?.push(n));

  return (
    <div style={{ display: "flex", gap: 36, minWidth: 760, padding: "var(--space-3)" }}>
      {["input", "calculation", "decision", "output"].map((type) => (
        <div key={type} style={{ display: "flex", flexDirection: "column", gap: 14, flex: type === "calculation" ? 2 : 1 }}>
          {columns[type].map((node) => (
            <div
              key={node.id}
              style={{
                border: `2px solid ${NODE_TYPE_COLOR[type]}`, borderRadius: "var(--radius-md)",
                padding: "10px 14px", fontSize: 12, fontWeight: 600, textAlign: "center",
                color: NODE_TYPE_COLOR[type], background: "#fff",
              }}
            >
              {node.label_fa}
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}
