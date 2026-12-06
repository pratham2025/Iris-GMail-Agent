interface IrisLogoProps {
  className?: string;
}

export function IrisLogo({ className = "h-9 w-9" }: IrisLogoProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 40 40"
      fill="none"
      className={className}
      aria-label="Iris Logo"
    >
      <defs>
        <linearGradient id="irisLogoBg" x1="4" y1="4" x2="36" y2="36" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0B57D0" />
          <stop offset="55%" stopColor="#4F46E5" />
          <stop offset="100%" stopColor="#7C3AED" />
        </linearGradient>
        <linearGradient id="irisLogoRing" x1="11" y1="11" x2="29" y2="29" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="50%" stopColor="#818CF8" />
          <stop offset="100%" stopColor="#C084FC" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="12" fill="url(#irisLogoBg)" />
      <path
        d="M6.5 20C9.8 14.3 14.6 11.5 20 11.5C25.4 11.5 30.2 14.3 33.5 20C30.2 25.7 25.4 28.5 20 28.5C14.6 28.5 9.8 25.7 6.5 20Z"
        fill="#FFFFFF"
        fillOpacity="0.96"
      />
      <circle cx="20" cy="20" r="6.8" fill="url(#irisLogoRing)" />
      <circle cx="20" cy="20" r="3.4" fill="#0F172A" />
      <circle cx="22.1" cy="17.9" r="1.35" fill="#FFFFFF" />
    </svg>
  );
}
