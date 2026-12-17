interface ErrorStateProps {
  title?: string;
  message: string;
}

export default function ErrorState({
  title = "We couldn’t load this page",
  message,
}: ErrorStateProps) {
  return (
    <section
      aria-labelledby="error-state-title"
      className="rounded-2xl border border-red-200 bg-red-50 p-6"
      role="alert"
    >
      <h1 className="text-lg font-semibold text-gray-950" id="error-state-title">
        {title}
      </h1>
      <p className="mt-2 text-sm text-gray-700">{message}</p>
    </section>
  );
}
