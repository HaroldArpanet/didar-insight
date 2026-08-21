import React from "react";

export function Card({ children, style, ...props }) {
  return (
    <div
      style={{
        background: "var(--color-white)",
        border: "1px solid var(--color-border)",
        borderRadius: "var(--radius-md)",
        boxShadow: "var(--shadow-card)",
        padding: "var(--space-5)",
        ...style,
      }}
      {...props}
    >
      {children}
    </div>
  );
}

export function Button({ children, variant = "primary", ...props }) {
  const styles = {
    primary: { background: "var(--color-brand)", color: "#fff", border: "none" },
    secondary: { background: "var(--color-white)", color: "var(--color-brand)", border: "1px solid var(--color-brand)" },
    ghost: { background: "transparent", color: "var(--color-text-secondary)", border: "1px solid var(--color-border)" },
  };
  return (
    <button
      style={{
        padding: "8px 18px",
        borderRadius: "var(--radius-sm)",
        fontFamily: "var(--font-sans)",
        fontSize: 14,
        fontWeight: 600,
        cursor: "pointer",
        transition: "opacity .15s",
        ...styles[variant],
      }}
      onMouseDown={(e) => (e.currentTarget.style.opacity = "0.85")}
      onMouseUp={(e) => (e.currentTarget.style.opacity = "1")}
      {...props}
    >
      {children}
    </button>
  );
}

const CATEGORY_LABELS = { GROW: "رشد", PROTECT: "حفاظت", FIX: "اصلاح", REDUCE: "کاهش" };
const CATEGORY_COLORS = {
  GROW: "var(--color-grow)",
  PROTECT: "var(--color-protect)",
  FIX: "var(--color-fix)",
  REDUCE: "var(--color-reduce)",
};

export function CategoryBadge({ category }) {
  const color = CATEGORY_COLORS[category] || "var(--color-text-muted)";
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        padding: "3px 12px",
        borderRadius: 999,
        fontSize: 12,
        fontWeight: 700,
        color,
        background: `color-mix(in srgb, ${color} 12%, white)`,
        border: `1px solid ${color}`,
      }}
    >
      <span style={{ width: 7, height: 7, borderRadius: "50%", background: color }} />
      {CATEGORY_LABELS[category] || category}
    </span>
  );
}

export function StatusPill({ status }) {
  const map = {
    succeeded: { label: "موفق", color: "var(--color-success)" },
    running: { label: "در حال اجرا", color: "var(--color-accent)" },
    queued: { label: "در صف", color: "var(--color-text-muted)" },
    failed: { label: "ناموفق", color: "var(--color-error)" },
    needs_review: { label: "نیاز به بررسی", color: "var(--color-fix, #b8860b)" },
  };
  const { label, color } = map[status] || { label: status, color: "var(--color-text-muted)" };
  return (
    <span style={{ color, fontWeight: 600, fontSize: 13, display: "inline-flex", alignItems: "center", gap: 6 }}>
      <span style={{ width: 8, height: 8, borderRadius: "50%", background: color, display: "inline-block" }} />
      {label}
    </span>
  );
}

export function EmptyState({ title, subtitle }) {
  return (
    <div style={{ textAlign: "center", padding: "var(--space-8) var(--space-4)", color: "var(--color-text-muted)" }}>
      <div style={{ fontSize: 16, fontWeight: 600, marginBottom: 6, color: "var(--color-text-secondary)" }}>{title}</div>
      {subtitle && <div style={{ fontSize: 13 }}>{subtitle}</div>}
    </div>
  );
}

export function Spinner() {
  return (
    <div
      style={{
        width: 20, height: 20, borderRadius: "50%",
        border: "3px solid var(--color-brand-surface)", borderTopColor: "var(--color-brand)",
        animation: "spin 0.8s linear infinite",
      }}
    />
  );
}
