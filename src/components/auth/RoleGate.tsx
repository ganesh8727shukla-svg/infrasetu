import { useEffect, useState, type ReactNode } from "react";
import { useNavigate } from "@tanstack/react-router";
import { me } from "@/api/auth";
import type { UserRole } from "@/types";

const HOME_BY_ROLE: Record<UserRole, "/admin/dashboard" | "/citizen" | "/contractor"> = {
  admin: "/admin/dashboard",
  citizen: "/citizen",
  contractor: "/contractor",
};

export function RoleGate({ role, children }: { role: UserRole; children: ReactNode }) {
  const navigate = useNavigate();
  const [allowed, setAllowed] = useState(false);

  useEffect(() => {
    let active = true;
    void me()
      .then((user) => {
        if (!active) return;
        if (!user) {
          void navigate({ to: "/login", search: { role }, replace: true });
          return;
        }
        if (user.role !== role) {
          void navigate({ to: HOME_BY_ROLE[user.role], replace: true });
          return;
        }
        setAllowed(true);
      })
      .catch(() => {
        if (active) void navigate({ to: "/login", search: { role }, replace: true });
      });
    return () => {
      active = false;
    };
  }, [navigate, role]);

  if (!allowed) {
    return (
      <div
        className="flex min-h-[45vh] items-center justify-center text-sm text-muted-foreground"
        role="status"
      >
        Checking your secure session…
      </div>
    );
  }

  return <>{children}</>;
}
