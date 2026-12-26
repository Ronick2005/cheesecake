import { Outlet } from "react-router";
import { NewTenantPage } from "../features/tenants/NewTenantPage";
import { useSession } from "./context";

export function NeedsTenant() {
  const { tenant } = useSession();
  // The key starts every page afresh when someone switches tenants.
  return tenant ? <Outlet key={tenant.slug} /> : <NewTenantPage />;
}
