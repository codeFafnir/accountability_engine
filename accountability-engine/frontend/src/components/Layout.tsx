import { NavLink, Outlet } from "react-router-dom";

const navItems = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/meetings", label: "Meetings" },
  { to: "/team", label: "Team" },
  { to: "/ingest", label: "Ingest" },
  { to: "/settings", label: "Settings" },
];

export function Layout(): JSX.Element {
  return (
    <div style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}>
      <header
        style={{
          background: "#fff",
          borderBottom: "1px solid #e5e7eb",
          padding: "0 1.5rem",
        }}
      >
        <div
          style={{
            maxWidth: 1200,
            margin: "0 auto",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            height: 56,
          }}
        >
          <span style={{ fontWeight: 600, fontSize: "0.95rem" }}>Accountability Engine</span>
          <nav style={{ display: "flex", gap: "0.25rem" }}>
            {navItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                style={({ isActive }) => ({
                  padding: "0.4rem 0.75rem",
                  borderRadius: 6,
                  fontSize: "0.875rem",
                  fontWeight: isActive ? 600 : 400,
                  background: isActive ? "#f3f4f6" : "transparent",
                  color: isActive ? "#1a1a1a" : "#666",
                })}
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main style={{ flex: 1, maxWidth: 1200, width: "100%", margin: "0 auto", padding: "1.5rem" }}>
        <Outlet />
      </main>
    </div>
  );
}
