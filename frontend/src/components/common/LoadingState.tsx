interface LoadingStateProps {
  label?: string;
}

export default function LoadingState({
  label = "Loading",
}: LoadingStateProps) {
  return (
    <div className="flex items-center gap-3 text-sm text-gray-600" role="status">
      <span
        aria-hidden="true"
        className="size-4 animate-spin rounded-full border-2 border-gray-300 border-t-green-600"
      />
      <span>{label}</span>
    </div>
  );
}
