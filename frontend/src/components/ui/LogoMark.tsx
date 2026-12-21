/** The BroadcastFlow mark: a message bubble sending out waves, on a burgundy
 *  tile. Same drawing as public/favicon.svg, but in theme colours so it
 *  adapts to dark mode. Decorative: pair it with visible text. */
export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" className={className}>
      <rect width="64" height="64" rx="16" fill="var(--color-primary)" />
      <g transform="translate(-2 2)">
        <path
          d="M15 22a7 7 0 0 1 7-7h18a7 7 0 0 1 7 7v12a7 7 0 0 1-7 7H26l-8 7v-7.6A7 7 0 0 1 15 34z"
          fill="var(--color-on-primary)"
        />
        <g fill="var(--color-primary)">
          <circle cx="23.5" cy="28" r="2.6" />
          <circle cx="31" cy="28" r="2.6" />
          <circle cx="38.5" cy="28" r="2.6" />
        </g>
        <g fill="none" stroke="var(--color-on-primary)" strokeLinecap="round" strokeWidth="3.5">
          <path d="M50 14a9 9 0 0 1 0 12.5" />
          <path d="M54.5 9.5a15 15 0 0 1 0 21.5" />
        </g>
      </g>
    </svg>
  );
}
