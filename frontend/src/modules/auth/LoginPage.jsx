import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Card } from "../../design-system/primitives";
import { useAuth } from "../../lib/AuthContext";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("ref_admin");
  const [password, setPassword] = useState("DidarDemo2026!");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(username, password);
      navigate("/");
    } catch (err) {
      setError(err.message || "ورود ناموفق بود.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", background: "var(--color-bg)" }}>
      <Card style={{ width: 360 }}>
        <div style={{ textAlign: "center", marginBottom: "var(--space-5)" }}>
          <div style={{ fontSize: 22, fontWeight: 700, color: "var(--color-brand)" }}>دیدار اینسایت</div>
          <div style={{ fontSize: 13, color: "var(--color-text-muted)", marginTop: 4 }}>هوش تجاری حساب‌های B2B</div>
        </div>
        <form onSubmit={submit}>
          <label style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>نام کاربری</label>
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            style={inputStyle}
          />
          <label style={{ fontSize: 13, color: "var(--color-text-secondary)" }}>رمز عبور</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            style={inputStyle}
          />
          {error && <div style={{ color: "var(--color-error)", fontSize: 13, marginBottom: 12 }}>{error}</div>}
          <Button type="submit" style={{ width: "100%" }} disabled={busy}>
            {busy ? "در حال ورود..." : "ورود"}
          </Button>
        </form>
        <div style={{ marginTop: 16, fontSize: 12, color: "var(--color-text-muted)", textAlign: "center" }}>
          حساب‌های نمایشی: ref_admin / ref_user (سازمان مرجع)، demo2_admin / demo2_user (سازمان دوم)
        </div>
      </Card>
    </div>
  );
}

const inputStyle = {
  display: "block",
  width: "100%",
  padding: "9px 12px",
  marginTop: 6,
  marginBottom: 16,
  borderRadius: "var(--radius-sm)",
  border: "1px solid var(--color-border)",
  fontFamily: "var(--font-sans)",
  fontSize: 14,
};
