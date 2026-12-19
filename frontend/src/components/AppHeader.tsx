import { useEffect, useId, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { ThemeToggle } from "./ThemeToggle";
import { buttonClasses } from "./ui/buttonClasses";
import { LogoMark } from "./ui/LogoMark";

const LINKS = [
  { to: "/", label: "Dashboard" },
  { to: "/history", label: "History" },
];

const linkClasses = ({ isActive }: { isActive: boolean }) =>
  `rounded-full px-4 py-2 text-sm font-medium transition-colors ${
    isActive
      ? "bg-[var(--color-primary-soft)] text-[var(--color-primary)]"
      : "text-[var(--color-muted)] hover:text-[var(--color-ink)] hover:bg-[var(--color-surface)]"
  }`;

/** Top navigation: brand, page links, theme toggle and the main call to
 *  action. On phones the links fold into a menu. */
export function AppHeader() {
  const [menuOpen, setMenuOpen] = useState(false);
  const navId = useId();
  const location = useLocation();

  // Close the phone menu after moving to another page.
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  return (
    <header className="sticky top-0 z-10 border-b border-[var(--color-border)] bg-[var(--color-canvas)]/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3 md:px-8">
        <Link to="/" className="flex items-center gap-2.5" aria-label="BroadcastFlow home">
          <LogoMark />
          <span className="font-display text-xl font-medium">BroadcastFlow</span>
        </Link>

        <nav
          id={navId}
          aria-label="Main"
          className={`${menuOpen ? "flex" : "hidden"} order-last w-full flex-col gap-1 md:order-none md:flex md:w-auto md:flex-row`}
        >
          {LINKS.map((link) => (
            <NavLink key={link.to} to={link.to} end={link.to === "/"} className={linkClasses}>
              {link.label}
            </NavLink>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          {/* Wrapped so "hidden" isn't overridden by the button's own display. */}
          <span className="hidden sm:block">
            <Link to="/campaign" className={buttonClasses("primary")}>
              New campaign
            </Link>
          </span>
          <button
            type="button"
            className={buttonClasses("secondary", "md:hidden px-4")}
            aria-expanded={menuOpen}
            aria-controls={navId}
            onClick={() => setMenuOpen((open) => !open)}
          >
            Menu
          </button>
        </div>
      </div>
      {/* On the smallest screens the call to action moves into the menu. */}
      {menuOpen && (
        <div className="px-4 pb-3 sm:hidden">
          <Link to="/campaign" className={buttonClasses("primary", "w-full")}>
            New campaign
          </Link>
        </div>
      )}
    </header>
  );
}
