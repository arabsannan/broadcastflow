import { useEffect, useId, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";

const LINKS = [
  { to: "/", label: "Dashboard" },
  { to: "/campaign", label: "New Campaign" },
  { to: "/history", label: "History" },
];

/** Navigation: a sidebar on wide screens, a top bar with a menu on phones. */
export function Sidebar() {
  const [menuOpen, setMenuOpen] = useState(false);
  const navId = useId();
  const location = useLocation();

  // Close the phone menu after moving to another page.
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  return (
    <aside className="shrink-0 border-b md:border-b-0 md:border-r border-[var(--color-border)] px-4 py-3 md:w-56 md:px-5 md:py-6 flex flex-col gap-3 md:gap-8">
      <div className="flex items-center justify-between">
        <Link to="/" className="font-display text-xl font-bold" aria-label="BroadcastFlow home">
          Broadcast<span className="text-[var(--color-signal)]">Flow</span>
        </Link>
        <button
          type="button"
          className="md:hidden px-3 py-1.5 rounded-lg border border-[var(--color-border)] text-sm"
          aria-expanded={menuOpen}
          aria-controls={navId}
          onClick={() => setMenuOpen((open) => !open)}
        >
          Menu
        </button>
      </div>
      <nav
        id={navId}
        aria-label="Main"
        className={`${menuOpen ? "flex" : "hidden"} md:flex flex-col gap-1`}
      >
        {LINKS.map((link) => (
          <NavLink
            key={link.to}
            to={link.to}
            end={link.to === "/"}
            className={({ isActive }) =>
              `px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? "bg-[var(--color-signal-soft)] text-[var(--color-signal)]"
                  : "text-[var(--color-muted)] hover:bg-[var(--color-surface)]"
              }`
            }
          >
            {link.label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
