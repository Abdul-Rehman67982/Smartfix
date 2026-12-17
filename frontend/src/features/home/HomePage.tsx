import { Link } from "react-router-dom";

export default function HomePage() {
  return (
    <section className="mx-auto max-w-3xl py-10 sm:py-16">
      <p className="text-sm font-semibold uppercase tracking-[0.16em] text-green-700">
        Home services, made simpler
      </p>
      <h1 className="mt-4 max-w-2xl text-4xl font-bold tracking-tight text-gray-950 sm:text-6xl">
        Reliable help for the work your home needs.
      </h1>
      <p className="mt-6 max-w-xl text-lg leading-8 text-gray-600">
        SmartFix brings customers and service professionals together across
        Pakistan.
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Link
          className="rounded-xl bg-gray-950 px-5 py-3 text-sm font-semibold text-white hover:bg-gray-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
          to="/register"
        >
          Get started
        </Link>
        <Link
          className="rounded-xl border border-gray-300 px-5 py-3 text-sm font-semibold text-gray-800 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
          to="/login"
        >
          Log in
        </Link>
      </div>
    </section>
  );
}
