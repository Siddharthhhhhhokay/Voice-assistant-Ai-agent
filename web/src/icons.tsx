import type { ReactNode } from "react";

const Icon = ({ children, size = 20 }: { children: ReactNode; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {children}
  </svg>
);
export const Mic = () => <Icon size={28}><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" /></Icon>;
export const Stop = () => <Icon size={28}><rect x="7.5" y="7.5" width="9" height="9" rx="1.5" fill="currentColor" /></Icon>;
export const Bars = () => <Icon size={28}><path className="bar" d="M7 10v4" /><path className="bar" d="M12 7v10" /><path className="bar" d="M17 10v4" /></Icon>;
export const Arrow = () => <Icon><path d="M12 19V5M6 11l6-6 6 6" /></Icon>;
export const Chevron = () => <Icon><path d="M6 15l6-6 6 6" /></Icon>;
export const Close = () => <Icon><path d="M6 6l12 12M18 6L6 18" /></Icon>;
export const Assist = () => <Icon><path d="M5 5h14v10H10l-5 4z" /></Icon>;
export const Check = () => <Icon size={18}><path d="M5 12.5l4.5 4.5L19 7.5" /></Icon>;
export const Sound = ({ off }: { off: boolean }) => (
  <Icon><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z" />{off ? <path d="M16 9.5l5 5M21 9.5l-5 5" /> : <path d="M15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11" />}</Icon>
);
export const Keyboard = () => <Icon><rect x="3" y="6.5" width="18" height="11" rx="2" /><path d="M7 10.5h.01M11 10.5h.01M15 10.5h.01M7.5 14h9" /></Icon>;
