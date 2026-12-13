// Line icons, drawn in the text colour (stroke="currentColor"); decorative, so hidden
// from screen readers: the button or link that holds one carries the label.
function Icon({ size = 24, width = 2, children }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {children}
    </svg>
  )
}

export const IconBack = () => <Icon width={2.2}><path d="M15 6l-6 6 6 6" /></Icon>
export const IconNext = ({ size = 18 }) => <Icon size={size} width={2.2}><path d="M9 6l6 6-6 6" /></Icon>
export const IconPlus = ({ size = 20 }) => <Icon size={size} width={2.2}><path d="M12 5v14M5 12h14" /></Icon>
export const IconCheck = ({ size = 16 }) => <Icon size={size} width={3}><path d="M5 12l5 5 9-10" /></Icon>
export const IconCards = () => (
  <Icon><rect x="4" y="3" width="11" height="15" rx="2" /><path d="M9 21h9a2 2 0 0 0 2-2V8" /></Icon>
)
export const IconChart = () => <Icon><path d="M5 20V10M12 20V4M19 20v-7" /></Icon>
export const IconUser = () => (
  <Icon><circle cx="12" cy="8" r="4" /><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6" /></Icon>
)
export const IconInfo = () => (
  <Icon><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></Icon>
)
