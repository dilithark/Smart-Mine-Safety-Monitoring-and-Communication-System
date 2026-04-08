interface StatusBadgeProps {
  status: 'safe' | 'intermediate' | 'warning' | 'on' | 'off';
  size?: 'sm' | 'md';
}

export function StatusBadge({ status, size = 'sm' }: StatusBadgeProps) {
  const styles = {
    safe: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
    intermediate: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
    warning: 'bg-red-500/20 text-red-400 border-red-500/30',
    on: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
    off: 'bg-zinc-700/50 text-zinc-500 border-zinc-700',
  };

  const sizeStyles = {
    sm: 'px-2 py-0.5 text-xs',
    md: 'px-3 py-1 text-sm',
  };

  const labels = {
    safe: 'Safe',
    intermediate: 'Caution',
    warning: 'Warning',
    on: 'On',
    off: 'Off',
  };

  return (
    <span className={`inline-flex items-center rounded-md border ${styles[status]} ${sizeStyles[size]}`}>
      {labels[status]}
    </span>
  );
}
