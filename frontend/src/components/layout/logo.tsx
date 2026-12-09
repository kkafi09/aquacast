export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="8" className="fill-primary" />
      <path d="M5 19c4-6 8-6 11 0s7 6 11 0" fill="none" stroke="white" strokeWidth="2.6" strokeLinecap="round" />
      <path d="M5 12c4-6 8-6 11 0s7 6 11 0" fill="none" stroke="white" strokeWidth="2.6" strokeLinecap="round" opacity=".6" />
    </svg>
  );
}
