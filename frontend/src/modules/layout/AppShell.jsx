import React, { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../../lib/AuthContext";
import ChatPanel from "../assistant/ChatPanel";

const NAV_ITEMS = [
  { to: "/", label: "خط پردازش داده", icon: "🗂️" },
  { to: "/rules", label: "موتور تصمیم", icon: "🧭" },
  { to: "/results", label: "نتایج و داشبورد", icon: "📊" },
  { to: "/integrations", label: "اتصالات", icon: "🔌" },
];

export default function AppShell() {
  const { user, logout } = useAuth();
  const [chatOpen, setChatOpen] = useState(false);

  return (
    <div style={{ display: "flex", height: "100vh" }}>
      <aside
        style={{
          width: 232, background: "var(--color-white)", borderInlineStart: "1px solid var(--color-border)",
          display: "flex", flexDirection: "column", padding: "var(--space-5) var(--space-3)",
        }}
      >
        <div style={{ fontSize: 18, fontWeight: 700, color: "var(--color-brand)", padding: "0 var(--space-2)", marginBottom: 4 }}>
          دیدار اینسایت
        </div>
        <div style={{ fontSize: 12, color: "var(--color-text-muted)", padding: "0 var(--space-2)", marginBottom: "var(--space-5)" }}>
          {user?.organization?.name}
        </div>
        <nav style={{ display: "flex", flexDirection: "column", gap: 4, flex: 1 }}>
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              style={({ isActive }) => ({
                display: "flex", alignItems: "center", gap: 10, padding: "10px 12px", borderRadius: "var(--radius-sm)",
                textDecoration: "none", fontSize: 14, fontWeight: 600,
                color: isActive ? "var(--color-brand)" : "var(--color-text-secondary)",
                background: isActive ? "var(--color-brand-surface)" : "transparent",
              })}
            >
              <span>{item.icon}</span>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div style={{ borderTop: "1px solid var(--color-border)", paddingTop: "var(--space-3)" }}>
          <div style={{ fontSize: 13, fontWeight: 600 }}>{user?.username}</div>
          <div style={{ fontSize: 12, color: "var(--color-text-muted)", marginBottom: 8 }}>
            {user?.role === "org_admin" ? "مدیر سازمان" : "کاربر سازمان"}
          </div>
          <button
            onClick={logout}
            style={{ background: "none", border: "none", color: "var(--color-error)", fontSize: 13, cursor: "pointer", padding: 0 }}
          >
            خروج
          </button>
        </div>
      </aside>

      <main style={{ flex: 1, overflow: "auto", padding: "var(--space-6)" }}>
        <Outlet />
      </main>

      <button
        onClick={() => setChatOpen((v) => !v)}
        style={{
          position: "fixed", bottom: 24, left: 24, width: 52, height: 52, borderRadius: "50%",
          background: "var(--color-brand)", color: "#fff", border: "none", fontSize: 22, cursor: "pointer",
          boxShadow: "var(--shadow-card)", zIndex: 20,
        }}
        title="دستیار هوشمند"
      >
        💬
      </button>
      {chatOpen && <ChatPanel onClose={() => setChatOpen(false)} />}
    </div>
  );
}
