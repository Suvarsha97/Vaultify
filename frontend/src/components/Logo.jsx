export default function Logo({ size = 30 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <path d="M16 2 4 6.5v8.8C4 22.6 9.1 28.4 16 30c6.9-1.6 12-7.4 12-14.7V6.5L16 2Z" fill="var(--violet-600)" />
      <path d="M16 7 9 9.6v5.5c0 4.5 3 8 7 9.2 4-1.2 7-4.7 7-9.2V9.6L16 7Z" fill="#fff" opacity="0.25" />
      <path d="m11.5 15.8 3.2 3.2 6-6.3" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}