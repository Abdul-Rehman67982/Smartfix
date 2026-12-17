import { NavLink, Outlet } from "react-router-dom";

interface RoleLayoutProps {
  audience: "Customer" | "Worker";
}

export default function RoleLayout({ audience }: RoleLayoutProps) {
  return (
    <section className="space-y-8">
      <div className="border-b border-gray-200 pb-5">
        <p className="text-sm font-medium text-green-700">{audience} workspace</p>
        <nav aria-label={`${audience} navigation`} className="mt-3">
          <NavLink
            className="rounded-lg px-3 py-2 text-sm font-semibold text-gray-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
            to={`/${audience.toLowerCase()}`}
          >
            Dashboard
          </NavLink>
          {audience === "Customer" && (
            <>
              <NavLink
                className="rounded-lg px-3 py-2 text-sm font-semibold text-gray-700 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
                to="/customer/marketplace"
              >
                Marketplace
              </NavLink>
              <NavLink
                className="rounded-lg px-3 py-2 text-sm font-semibold text-gray-700 hover:bg-gray-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-green-700"
                to="/customer/profile"
              >
                Profile & addresses
              </NavLink>
            </>
          )}
        </nav>
      </div>
      <Outlet />
    </section>
  );
}
