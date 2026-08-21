import React, { useEffect, useRef, useState } from "react";
import { Button, Card, EmptyState, StatusPill } from "../../design-system/primitives";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/AuthContext";
import CreatePipelineModal from "./CreatePipelineModal";

const TERMINAL_STATUSES = ["succeeded", "failed", "needs_review"];

function PipelinesPanel({ onImportStarted }) {
  const { user } = useAuth();
  const [pipelines, setPipelines] = useState([]);
  const [showCreate, setShowCreate] = useState(false);
  const [importingId, setImportingId] = useState(null);

  const load = () => api.get("/datapipeline/pipelines/").then((d) => setPipelines(d.results || d));

  useEffect(() => {
    load();
  }, []);

  const approve = async (versionId) => {
    await api.post(`/datapipeline/versions/${versionId}/approve/`, {});
    load();
  };

  const importFile = async (pipelineId, file) => {
    const form = new FormData();
    form.append("file", file);
    await api.post(`/datapipeline/pipelines/${pipelineId}/import/`, form);
    onImportStarted?.();
  };

  return (
    <Card style={{ marginBottom: "var(--space-5)" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <strong style={{ fontSize: 14 }}>خط‌های پردازش</strong>
        {user?.role === "org_admin" && (
          <Button variant="secondary" onClick={() => setShowCreate(true)}>+ ساخت خط پردازش جدید</Button>
        )}
      </div>
      {pipelines.length === 0 ? (
        <div style={{ fontSize: 13, color: "var(--color-text-muted)" }}>هنوز خط پردازشی ساخته نشده.</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {pipelines.map((p) => (
            <div key={p.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "var(--space-3)", background: "var(--color-bg)", borderRadius: "var(--radius-sm)", fontSize: 13 }}>
              <div>
                <strong>{p.name}</strong>
                <span style={{ color: "var(--color-text-muted)", marginInlineStart: 8 }}>
                  {p.latest_version ? `نسخه ${p.latest_version.version_number} — ${p.latest_version.status}` : "بدون نسخه"}
                  {p.latest_version?.authored_by && ` (${p.latest_version.authored_by})`}
                </span>
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                {p.latest_version?.status === "testing" && user?.role === "org_admin" && (
                  <Button variant="secondary" onClick={() => approve(p.latest_version.id)}>تأیید نسخه</Button>
                )}
                {p.latest_version?.status === "approved" && user?.role === "org_admin" && (
                  <label style={{ cursor: "pointer" }}>
                    <span style={{ color: "var(--color-accent)", fontSize: 13 }}>
                      {importingId === p.id ? "در حال ارسال..." : "وارد کردن فایل"}
                    </span>
                    <input
                      type="file" accept=".xlsx" style={{ display: "none" }}
                      onChange={async (e) => {
                        const f = e.target.files?.[0];
                        if (!f) return;
                        setImportingId(p.id);
                        await importFile(p.id, f);
                        setImportingId(null);
                        e.target.value = "";
                      }}
                    />
                  </label>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
      {showCreate && (
        <CreatePipelineModal onClose={() => setShowCreate(false)} onCreated={() => { setShowCreate(false); load(); }} />
      )}
    </Card>
  );
}

export default function PipelineMonitorPage() {
  const [runs, setRuns] = useState([]);
  const [selectedRunId, setSelectedRunId] = useState(null);
  const [selectedRun, setSelectedRun] = useState(null);
  const [showTechnical, setShowTechnical] = useState(false);
  const [loading, setLoading] = useState(true);
  const pollRef = useRef(null);

  const loadRuns = async () => {
    const data = await api.get("/datapipeline/runs/");
    setRuns(data.results || data);
    setLoading(false);
    if (!selectedRunId && (data.results || data).length) {
      setSelectedRunId((data.results || data)[0].id);
    }
  };

  useEffect(() => {
    loadRuns();
  }, []);

  useEffect(() => {
    if (!selectedRunId) return;
    let active = true;
    const load = async () => {
      const data = await api.get(`/datapipeline/runs/${selectedRunId}/`);
      if (active) setSelectedRun(data);
      if (data && !TERMINAL_STATUSES.includes(data.status)) {
        pollRef.current = setTimeout(load, 5000);
      }
    };
    load();
    return () => {
      active = false;
      clearTimeout(pollRef.current);
    };
  }, [selectedRunId]);

  return (
    <div>
      <h1 style={{ fontSize: 22, marginBottom: 4 }}>خط پردازش داده</h1>
      <p style={{ color: "var(--color-text-muted)", marginBottom: "var(--space-5)", fontSize: 14 }}>
        وضعیت اجراهای بارگذاری و پاک‌سازی داده — از فایل اکسل تا جدول‌های تمیز.
      </p>

      <PipelinesPanel onImportStarted={loadRuns} />

      <div style={{ display: "grid", gridTemplateColumns: "320px 1fr", gap: "var(--space-5)", alignItems: "start" }}>
        <Card style={{ padding: "var(--space-2)" }}>
          {loading ? (
            <div style={{ padding: 20 }}>در حال بارگذاری...</div>
          ) : runs.length === 0 ? (
            <EmptyState title="هنوز اجرایی وجود ندارد" />
          ) : (
            runs.map((run) => (
              <div
                key={run.id}
                onClick={() => setSelectedRunId(run.id)}
                style={{
                  padding: "var(--space-3)", borderRadius: "var(--radius-sm)", cursor: "pointer",
                  background: run.id === selectedRunId ? "var(--color-brand-surface)" : "transparent",
                  marginBottom: 4,
                }}
              >
                <div style={{ fontSize: 13, fontWeight: 600 }}>{run.pipeline_name}</div>
                <div style={{ fontSize: 12, color: "var(--color-text-muted)", marginTop: 2 }}>
                  {new Date(run.created_at).toLocaleString("fa-IR")}
                </div>
                <div style={{ marginTop: 6 }}>
                  <StatusPill status={run.status} />
                </div>
              </div>
            ))
          )}
        </Card>

        <Card>
          {!selectedRun ? (
            <EmptyState title="یک اجرا را از فهرست انتخاب کنید" />
          ) : (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "var(--space-4)" }}>
                <div>
                  <div style={{ fontSize: 16, fontWeight: 700 }}>{selectedRun.pipeline_name}</div>
                  <StatusPill status={selectedRun.status} />
                </div>
                <div style={{ display: "flex", gap: "var(--space-5)", fontSize: 13, color: "var(--color-text-muted)" }}>
                  <div>ردیف ورودی: <strong style={{ color: "var(--color-text-primary)" }}>{selectedRun.row_count_in ?? "—"}</strong></div>
                  <div>ردیف خروجی: <strong style={{ color: "var(--color-text-primary)" }}>{selectedRun.row_count_out ?? "—"}</strong></div>
                  <div>رکورد مبهم: <strong style={{ color: "var(--color-text-primary)" }}>{selectedRun.flagged_identity_row_count ?? 0}</strong></div>
                </div>
              </div>

              {selectedRun.error_detail && (
                <div style={{ background: "#fff2f2", border: "1px solid var(--color-error)", color: "var(--color-error)", padding: "var(--space-3)", borderRadius: "var(--radius-sm)", marginBottom: "var(--space-4)", fontSize: 13 }}>
                  {selectedRun.error_detail}
                </div>
              )}

              <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 8 }}>
                <label style={{ fontSize: 12, color: "var(--color-text-muted)", display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                  <input type="checkbox" checked={showTechnical} onChange={(e) => setShowTechnical(e.target.checked)} />
                  نمایش جزئیات فنی
                </label>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {(selectedRun.steps || []).map((step) => (
                  <div key={step.id} style={{ display: "flex", gap: 12, alignItems: "flex-start", padding: "var(--space-3)", borderRadius: "var(--radius-sm)", background: "var(--color-bg)" }}>
                    <div style={{ minWidth: 24 }}>
                      {step.status === "succeeded" ? "✅" : step.status === "failed" ? "⛔" : "⏳"}
                    </div>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontSize: 13, fontWeight: 600 }}>{step.step_name}</div>
                      <div style={{ fontSize: 13, color: "var(--color-text-secondary)", marginTop: 2 }}>
                        {step.plain_language_narration_fa}
                      </div>
                      {showTechnical && (
                        <pre style={{ fontSize: 11, marginTop: 6, background: "#fff", padding: 8, borderRadius: 4, overflowX: "auto", direction: "ltr", textAlign: "left" }}>
                          {step.technical_log}
                        </pre>
                      )}
                    </div>
                    {step.duration_ms != null && (
                      <div style={{ fontSize: 12, color: "var(--color-text-muted)" }}>{step.duration_ms} ms</div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
