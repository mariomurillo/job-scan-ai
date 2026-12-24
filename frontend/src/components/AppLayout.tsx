import { NavLink, Outlet } from "react-router-dom";
import { strings } from "../strings";

const link = ({ isActive }: { isActive: boolean }) => ({
  padding: "8px 12px",
  borderRadius: "var(--radius)",
  textDecoration: "none",
  fontWeight: isActive ? 700 : 500,
  color: isActive ? "var(--color-primary)" : "var(--color-text)",
});

export default function AppLayout() {
  return (
    <>
      <a href="#main" style={{ position: "absolute", left: -9999 }} onFocus={(e) => (e.currentTarget.style.left = "8px")} onBlur={(e) => (e.currentTarget.style.left = "-9999px")}>
        {strings.app.skipToContent}
      </a>
      <header style={{ background: "var(--color-surface)", borderBottom: "1px solid var(--color-border)" }}>
        <div style={{ maxWidth: 1200, margin: "0 auto", padding: "12px 16px", display: "flex", gap: 24, alignItems: "center" }}>
          <strong style={{ fontSize: 20 }}>{strings.app.name}</strong>
          <nav aria-label="Main" style={{ display: "flex", gap: 8 }}>
            <NavLink to="/" end style={link}>{strings.app.navNewScan}</NavLink>
            <NavLink to="/history" style={link}>{strings.app.navHistory}</NavLink>
            <NavLink to="/settings" style={link}>{strings.app.navSettings}</NavLink>
          </nav>
        </div>
      </header>
      <main id="main" style={{ maxWidth: 1200, margin: "0 auto", padding: "24px 16px" }}>
        <Outlet />
      </main>
    </>
  );
}
