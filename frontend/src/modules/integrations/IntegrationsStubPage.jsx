import React, { useEffect, useState } from "react";
import { Card } from "../../design-system/primitives";
import { api } from "../../lib/api";

export default function IntegrationsStubPage() {
  const [integrations, setIntegrations] = useState([]);

  useEffect(() => {
    api.get("/integrations/").then(setIntegrations);
  }, []);

  return (
    <div>
      <h1 style={{ fontSize: 22, marginBottom: 4 }}>اتصالات</h1>
      <p style={{ color: "var(--color-text-muted)", marginBottom: "var(--space-5)", fontSize: 14 }}>
        این پلتفرم برای اتصال به ابزارهای فروش و CRM شما طراحی شده است.
      </p>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "var(--space-4)" }}>
        {integrations.map((integ) => (
          <Card key={integ.key} style={{ opacity: 0.75 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <strong style={{ fontSize: 15 }}>{integ.name_fa}</strong>
              <span style={{ fontSize: 11, background: "var(--color-bg)", color: "var(--color-text-muted)", padding: "3px 10px", borderRadius: 999 }}>
                به‌زودی
              </span>
            </div>
            <p style={{ fontSize: 13, color: "var(--color-text-secondary)", marginTop: 8 }}>{integ.tooltip_fa}</p>
            <button disabled style={{ marginTop: 12, padding: "7px 16px", borderRadius: "var(--radius-sm)", border: "1px solid var(--color-border)", background: "var(--color-bg)", color: "var(--color-text-muted)", cursor: "not-allowed" }}>
              فعال‌سازی
            </button>
          </Card>
        ))}
      </div>
    </div>
  );
}
