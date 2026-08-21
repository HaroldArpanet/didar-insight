import React, { useEffect, useRef, useState } from "react";
import { Button, Card, CategoryBadge, EmptyState, Spinner } from "../../design-system/primitives";
import { api } from "../../lib/api";

export default function ResultsBrowserPage() {
  const [decisions, setDecisions] = useState(null);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const [trace, setTrace] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  // Guards against the initial unfiltered load's response arriving AFTER a
  // subsequent search's response and clobbering it — fetch responses are not
  // guaranteed to resolve in request order (real race condition, caught by
  // the E2E suite: a fast search right after mount intermittently showed the
  // unfiltered list instead of the search result).
  const latestRequestId = useRef(0);

  const load = async (q) => {
    const requestId = ++latestRequestId.current;
    const data = await api.get("/rules-engine/decisions/", { latest_run_only: 1, search: q || "" });
    if (requestId === latestRequestId.current) {
      setDecisions(data.results || data);
    }
  };

  useEffect(() => {
    load("");
  }, []);

  const openTrace = async (decision) => {
    setSelected(decision);
    const data = await api.get(`/rules-engine/decisions/${decision.id}/trace/`);
    setTrace(data);
  };

  const runAnalysis = async () => {
    setAnalyzing(true);
    try {
      const res = await api.post("/analytics/quick-analysis/", {});
      setAnalysis(res.summary_fa);
    } finally {
      setAnalyzing(false);
    }
  };

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "var(--space-5)" }}>
        <div>
          <h1 style={{ fontSize: 22, marginBottom: 4 }}>نتایج و داشبورد</h1>
          <p style={{ color: "var(--color-text-muted)", fontSize: 14 }}>
            آخرین دسته‌بندی هر مشتری — برای مشاهده دلیل کامل، روی ردیف کلیک کنید.
          </p>
        </div>
        <Button onClick={runAnalysis} disabled={analyzing}>
          {analyzing ? "در حال تحلیل..." : "تحلیل داشبورد با هوش مصنوعی"}
        </Button>
      </div>

      {analysis && (
        <Card style={{ marginBottom: "var(--space-5)", background: "var(--color-brand-subtle)", borderColor: "var(--color-brand)" }}>
          <strong style={{ fontSize: 13 }}>مشاهده تحلیل هوش مصنوعی</strong>
          <p style={{ fontSize: 14, marginTop: 8, whiteSpace: "pre-wrap" }}>{analysis}</p>
        </Card>
      )}

      <input
        placeholder="جستجوی مشتری با شناسه..."
        value={search}
        onChange={(e) => {
          setSearch(e.target.value);
          load(e.target.value);
        }}
        style={{ width: 320, padding: "9px 12px", borderRadius: "var(--radius-sm)", border: "1px solid var(--color-border)", marginBottom: "var(--space-4)", fontFamily: "var(--font-sans)" }}
      />

      <Card style={{ padding: 0 }}>
        {decisions === null ? (
          <div style={{ padding: 20 }}><Spinner /></div>
        ) : decisions.length === 0 ? (
          <EmptyState title="هنوز اجرای موفقی از موتور تصمیم وجود ندارد" />
        ) : (
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
            <thead>
              <tr style={{ textAlign: "right", borderBottom: "1px solid var(--color-border)", color: "var(--color-text-muted)" }}>
                <th style={th}>شناسه مشتری</th>
                <th style={th}>دسته</th>
                <th style={th}>حاشیه سود واقعی</th>
                <th style={th}>شکایات</th>
                <th style={th}></th>
              </tr>
            </thead>
            <tbody>
              {decisions.map((d) => (
                <tr key={d.id} onClick={() => openTrace(d)} style={{ borderBottom: "1px solid var(--color-border)", cursor: "pointer" }}>
                  <td style={td}>
                    {d.customer_source_id}
                    {d.is_low_confidence && (
                      <span title="هویت این مشتری مبهم است" style={{ marginInlineStart: 6, color: "var(--color-fix)" }}>⚠️</span>
                    )}
                  </td>
                  <td style={td}><CategoryBadge category={d.category} /></td>
                  <td style={td}>
                    {d.scores?.real_margin?.real_margin_pct != null
                      ? `${(d.scores.real_margin.real_margin_pct * 100).toFixed(1)}%`
                      : "نامعلوم"}
                  </td>
                  <td style={td}>{d.scores?.complaint_severity?.complaint_count ?? 0}</td>
                  <td style={td}>›</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {selected && (
        <div
          onClick={() => setSelected(null)}
          style={{ position: "fixed", inset: 0, background: "rgba(50,55,60,0.4)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 30 }}
        >
          <div onClick={(e) => e.stopPropagation()} style={{ background: "#fff", borderRadius: "var(--radius-lg)", padding: "var(--space-5)", width: 520, maxHeight: "80vh", overflowY: "auto" }}>
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
              <h2 style={{ fontSize: 16 }}>مشتری {selected.customer_source_id}</h2>
              <button onClick={() => setSelected(null)} style={{ border: "none", background: "none", cursor: "pointer" }}>✕</button>
            </div>
            <CategoryBadge category={selected.category} />
            <p style={{ fontSize: 14, marginTop: 12 }}>{selected.explanation_fa}</p>
            <div style={{ background: "var(--color-brand-subtle)", padding: 12, borderRadius: "var(--radius-sm)", marginTop: 8, fontSize: 13 }}>
              <strong>اقدام پیشنهادی:</strong> {selected.recommendation_fa}
            </div>
            <h3 style={{ fontSize: 13, marginTop: 16 }}>روند استدلال</h3>
            <ol style={{ fontSize: 13, paddingInlineStart: 18 }}>
              {(selected.reasoning_trace || []).map((step, i) => (
                <li key={i} style={{ marginBottom: 6 }}>
                  <strong>{step.step}:</strong> {step.detail}
                </li>
              ))}
            </ol>
            {trace && (
              <details style={{ marginTop: 12, fontSize: 12 }}>
                <summary style={{ cursor: "pointer", color: "var(--color-text-muted)" }}>مشاهده گام‌های اجرای گراف (فنی)</summary>
                <pre style={{ direction: "ltr", textAlign: "left", overflowX: "auto", background: "var(--color-bg)", padding: 8, borderRadius: 6 }}>
                  {JSON.stringify(trace.node_logs, null, 2)}
                </pre>
              </details>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

const th = { padding: "10px 14px", fontWeight: 600 };
const td = { padding: "10px 14px" };
