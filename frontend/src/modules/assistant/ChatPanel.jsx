import React, { useState } from "react";
import { api } from "../../lib/api";
import { Spinner } from "../../design-system/primitives";

export default function ChatPanel({ onClose }) {
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([
    { role: "assistant", content: "سلام! می‌توانید درباره مشتریان، وضعیت خط پردازش، یا دسته‌بندی حساب‌ها از من بپرسید." },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  const send = async () => {
    if (!input.trim() || busy) return;
    const userMessage = input;
    setMessages((m) => [...m, { role: "user", content: userMessage }]);
    setInput("");
    setBusy(true);
    try {
      const res = await api.post("/assistant/send/", { session: sessionId, message: userMessage });
      setSessionId(res.session);
      setMessages((m) => [...m, { role: "assistant", content: res.reply }]);
    } catch (err) {
      setMessages((m) => [...m, { role: "assistant", content: `خطا: ${err.message}` }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      style={{
        position: "fixed", bottom: 90, left: 24, width: 360, height: 480, background: "#fff",
        borderRadius: "var(--radius-lg)", boxShadow: "var(--shadow-card)", border: "1px solid var(--color-border)",
        display: "flex", flexDirection: "column", zIndex: 20,
      }}
    >
      <div style={{ padding: "var(--space-3) var(--space-4)", borderBottom: "1px solid var(--color-border)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <strong style={{ fontSize: 14 }}>دستیار هوشمند</strong>
        <button onClick={onClose} style={{ border: "none", background: "none", cursor: "pointer", fontSize: 16 }}>✕</button>
      </div>
      <div style={{ flex: 1, overflowY: "auto", padding: "var(--space-3) var(--space-4)", display: "flex", flexDirection: "column", gap: 10 }}>
        {messages.map((m, i) => (
          <div
            key={i}
            style={{
              alignSelf: m.role === "user" ? "flex-end" : "flex-start",
              background: m.role === "user" ? "var(--color-brand)" : "var(--color-bg)",
              color: m.role === "user" ? "#fff" : "var(--color-text-primary)",
              padding: "8px 12px", borderRadius: "var(--radius-md)", fontSize: 13, maxWidth: "85%", whiteSpace: "pre-wrap",
            }}
          >
            {m.content}
          </div>
        ))}
        {busy && <Spinner />}
      </div>
      <div style={{ padding: "var(--space-3)", borderTop: "1px solid var(--color-border)", display: "flex", gap: 8 }}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && send()}
          placeholder="سوال خود را بپرسید..."
          style={{ flex: 1, padding: "8px 10px", borderRadius: "var(--radius-sm)", border: "1px solid var(--color-border)", fontFamily: "var(--font-sans)" }}
        />
        <button onClick={send} style={{ background: "var(--color-brand)", color: "#fff", border: "none", borderRadius: "var(--radius-sm)", padding: "0 14px", cursor: "pointer" }}>
          ↑
        </button>
      </div>
    </div>
  );
}
