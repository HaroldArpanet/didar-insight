import React, { useState } from "react";
import { Button } from "../../design-system/primitives";
import { api } from "../../lib/api";

const TARGET_DOMAINS = [
  { value: "customers", label: "مشتریان" },
  { value: "products", label: "محصولات" },
  { value: "invoices", label: "فاکتورها" },
  { value: "sales", label: "فروش" },
  { value: "cost_components", label: "اجزای هزینه تحقق" },
  { value: "collections", label: "وصول" },
  { value: "complaints", label: "شکایات" },
  { value: "crm_interactions", label: "تعاملات CRM" },
];

export default function CreatePipelineModal({ onClose, onCreated }) {
  const [targetDomain, setTargetDomain] = useState("customers");
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const submit = async () => {
    if (!file) return;
    setBusy(true);
    setMessage("");
    try {
      const form = new FormData();
      form.append("target_domain", targetDomain);
      form.append("file", file);
      await api.post("/datapipeline/pipelines/create-from-sample/", form);
      setMessage("ساخت خط پردازش در پس‌زمینه آغاز شد — DeepSeek کد را می‌نویسد، آزمایش می‌کند و در صورت نیاز اصلاح می‌کند. این ممکن است تا یک دقیقه طول بکشد.");
      setTimeout(() => {
        onCreated?.();
      }, 3000);
    } catch (err) {
      setMessage(`خطا: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      onClick={onClose}
      style={{ position: "fixed", inset: 0, background: "rgba(50,55,60,0.4)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 30 }}
    >
      <div onClick={(e) => e.stopPropagation()} style={{ background: "#fff", borderRadius: "var(--radius-lg)", padding: "var(--space-5)", width: 440 }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
          <h2 style={{ fontSize: 16 }}>ساخت خط پردازش جدید</h2>
          <button onClick={onClose} style={{ border: "none", background: "none", cursor: "pointer" }}>✕</button>
        </div>
        <p style={{ fontSize: 13, color: "var(--color-text-secondary)", marginBottom: 16 }}>
          یک نمونه فایل اکسل آپلود کنید. سیستم ساختار آن را بررسی و کد پاک‌سازی مخصوص همین فایل را
          می‌نویسد — نه کل فایل، فقط ساختار و چند ردیف نمونه برای هوش مصنوعی ارسال می‌شود.
        </p>

        <label style={{ fontSize: 13, color: "var(--color-text-secondary)", display: "block", marginBottom: 6 }}>دامنه هدف</label>
        <select
          value={targetDomain}
          onChange={(e) => setTargetDomain(e.target.value)}
          style={{ width: "100%", padding: "8px 10px", borderRadius: "var(--radius-sm)", border: "1px solid var(--color-border)", marginBottom: 16, fontFamily: "var(--font-sans)" }}
        >
          {TARGET_DOMAINS.map((d) => (
            <option key={d.value} value={d.value}>{d.label}</option>
          ))}
        </select>

        <label style={{ fontSize: 13, color: "var(--color-text-secondary)", display: "block", marginBottom: 6 }}>فایل نمونه (Excel)</label>
        <input type="file" accept=".xlsx" onChange={(e) => setFile(e.target.files?.[0] || null)} style={{ marginBottom: 16 }} />

        {message && (
          <div style={{ fontSize: 13, padding: "var(--space-3)", borderRadius: "var(--radius-sm)", background: "var(--color-brand-subtle)", marginBottom: 16 }}>
            {message}
          </div>
        )}

        <Button onClick={submit} disabled={!file || busy} style={{ width: "100%" }}>
          {busy ? "در حال ارسال..." : "ساخت خط پردازش"}
        </Button>
      </div>
    </div>
  );
}
