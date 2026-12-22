import { createFileRoute, Outlet } from "@tanstack/react-router";
import { AppShell } from "@/components/layout/AppShell";
import { RoleGate } from "@/components/auth/RoleGate";
import { useMockStoreSync } from "@/hooks/useInfraData";

export const Route = createFileRoute("/admin")({
  component: AdminLayout,
});

function AdminLayout() {
  useMockStoreSync();
  return (
    <RoleGate role="admin">
      <AppShell>
        <Outlet />
      </AppShell>
    </RoleGate>
  );
}
