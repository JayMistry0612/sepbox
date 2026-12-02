import {
  Check,
  ChevronRight,
  Copy,
  Download,
  ExternalLink,
  Pause,
  Play,
  RefreshCw,
  Terminal,
  Trash2,
  X,
  Zap,
} from "lucide-react";

export function SepboxCubeMark({
  className = "w-4 h-4",
}: {
  className?: string;
}) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M12 2.25L20.5 7.15V16.85L12 21.75L3.5 16.85V7.15L12 2.25Z"
        fill="#18181C"
        stroke="#C85228"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path
        d="M12 2.25L20.5 7.15L12 12L3.5 7.15L12 2.25Z"
        fill="#C85228"
        fillOpacity="0.32"
      />
      <path
        d="M12 12V21.75M12 12L20.5 7.15M12 12L3.5 7.15"
        stroke="#F27A4B"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function PlayIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <Play className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function PauseIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <Pause className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function CopyIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <Copy className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function CheckIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <Check className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function TrashIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <Trash2 className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function TerminalIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <Terminal className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function ZapIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <Zap className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function RefreshIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <RefreshCw className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function CloseIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return <X className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function ChevronRightIcon({
  className = "w-3.5 h-3.5",
}: {
  className?: string;
}) {
  return (
    <ChevronRight className={className} strokeWidth={1.75} aria-hidden="true" />
  );
}

export function ExternalIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return (
    <ExternalLink className={className} strokeWidth={1.75} aria-hidden="true" />
  );
}

export function DownloadIcon({ className = "w-3.5 h-3.5" }: { className?: string }) {
  return (
    <Download className={className} strokeWidth={1.75} aria-hidden="true" />
  );
}
