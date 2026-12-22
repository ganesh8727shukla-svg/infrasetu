import { Link, useNavigate } from "@tanstack/react-router";
import {
  Bell,
  ChevronDown,
  CircleHelp,
  Globe,
  LogOut,
  Menu,
  PanelLeft,
  Search,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { APP_NAME, APP_TAGLINE, LANGUAGES } from "@/config";
import { timeAgo } from "@/utils/format";
import { logout } from "@/api/auth";
import { listNotifications, markNotificationRead } from "@/api/notifications";
import { useAssets, useWorkOrders } from "@/hooks/useInfraData";

export function BrandMark({ subtitle = true }: { subtitle?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="flex size-9 items-center justify-center rounded-md bg-brand-blue text-navy-foreground">
        <ShieldCheck className="size-5" aria-hidden="true" />
      </span>
      <span className="leading-tight">
        <span className="block text-[15px] font-semibold tracking-tight text-navy-foreground">
          {APP_NAME}
        </span>
        {subtitle && (
          <span className="block text-[11px] text-navy-foreground/70">{APP_TAGLINE}</span>
        )}
      </span>
    </div>
  );
}

export function Header({
  onToggleSidebar,
  onOpenMobileNav,
}: {
  onToggleSidebar?: () => void;
  onOpenMobileNav?: () => void;
}) {
  const [lang, setLang] = useState("English");
  const [searchTerm, setSearchTerm] = useState("");
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const assets = useAssets();
  const workOrders = useWorkOrders();
  const notificationQuery = useQuery({ queryKey: ["notifications"], queryFn: listNotifications });
  const markRead = useMutation({
    mutationFn: (id: string) => markNotificationRead(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const notifications = notificationQuery.data ?? [];
  const unreadCount = notifications.filter((notification) => !notification.read).length;
  const matchingAssets = useMemo(() => {
    const term = searchTerm.trim().toLocaleLowerCase();
    if (!term) return [];
    return (assets.data ?? [])
      .filter((asset) =>
        `${asset.assetCode} ${asset.name} ${asset.location} ${asset.district}`
          .toLocaleLowerCase()
          .includes(term),
      )
      .slice(0, 4);
  }, [assets.data, searchTerm]);
  const matchingWorkOrders = useMemo(() => {
    const term = searchTerm.trim().toLocaleLowerCase();
    if (!term) return [];
    return (workOrders.data ?? [])
      .filter((order) =>
        `${order.id} ${order.assetId} ${order.issue}`.toLocaleLowerCase().includes(term),
      )
      .slice(0, 4);
  }, [searchTerm, workOrders.data]);

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 bg-navy px-3 text-navy-foreground sm:px-4">
      {onOpenMobileNav && (
        <Button
          variant="ghost"
          size="icon"
          className="text-navy-foreground hover:bg-navy-2 lg:hidden"
          aria-label="Open navigation"
          onClick={onOpenMobileNav}
        >
          <Menu className="size-5" />
        </Button>
      )}
      {onToggleSidebar && (
        <Button
          variant="ghost"
          size="icon"
          className="hidden text-navy-foreground hover:bg-navy-2 lg:inline-flex"
          aria-label="Toggle sidebar"
          onClick={onToggleSidebar}
        >
          <PanelLeft className="size-5" />
        </Button>
      )}

      <Link to="/" className="shrink-0">
        <BrandMark />
      </Link>

      <div className="relative ml-auto hidden max-w-xs flex-1 md:block">
        <Search
          className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-navy-foreground/60"
          aria-hidden="true"
        />
        <Input
          type="search"
          placeholder="Search assets, work orders…"
          aria-label="Search assets and work orders"
          value={searchTerm}
          onChange={(event) => setSearchTerm(event.target.value)}
          className="h-9 border-white/15 bg-white/10 pl-8 text-sm text-navy-foreground placeholder:text-navy-foreground/60 focus-visible:ring-white/40"
        />
        {searchTerm.trim() && (
          <div className="absolute top-full right-0 left-0 z-50 mt-2 max-h-80 overflow-auto rounded-md border border-border bg-popover p-2 text-popover-foreground shadow-lg">
            {matchingAssets.length > 0 && (
              <div className="mb-1">
                <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Infrastructure assets
                </p>
                {matchingAssets.map((asset) => (
                  <Link
                    key={asset.id}
                    to="/admin/assets/$assetId"
                    params={{ assetId: asset.id }}
                    onClick={() => setSearchTerm("")}
                    className="block rounded px-2 py-2 hover:bg-accent"
                  >
                    <span className="block text-sm font-medium">
                      {asset.assetCode} · {asset.name}
                    </span>
                    <span className="block text-xs text-muted-foreground">{asset.location}</span>
                  </Link>
                ))}
              </div>
            )}
            {matchingWorkOrders.length > 0 && (
              <div>
                <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Work orders
                </p>
                {matchingWorkOrders.map((order) => (
                  <Link
                    key={order.id}
                    to="/admin/work-orders/$workOrderId"
                    params={{ workOrderId: order.id }}
                    onClick={() => setSearchTerm("")}
                    className="block rounded px-2 py-2 hover:bg-accent"
                  >
                    <span className="block text-sm font-medium">
                      {order.id} · {order.issue}
                    </span>
                    <span className="block text-xs text-muted-foreground">
                      {order.assetId} · {order.status}
                    </span>
                  </Link>
                ))}
              </div>
            )}
            {matchingAssets.length === 0 && matchingWorkOrders.length === 0 && (
              <p className="px-2 py-3 text-sm text-muted-foreground">
                {assets.isLoading || workOrders.isLoading
                  ? "Loading infrastructure records…"
                  : "No matching assets or work orders."}
              </p>
            )}
          </div>
        )}
      </div>

      <div className="ml-auto flex items-center gap-0.5 md:ml-0">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              className="relative text-navy-foreground hover:bg-navy-2"
              aria-label={`Notifications, ${unreadCount} unread`}
            >
              <Bell className="size-5" />
              {unreadCount > 0 && (
                <span className="absolute top-1.5 right-1.5 size-2 rounded-full bg-moderate" />
              )}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-80">
            <DropdownMenuLabel>Notifications</DropdownMenuLabel>
            <DropdownMenuSeparator />
            {notificationQuery.isError ? (
              <DropdownMenuItem disabled>Notifications are unavailable.</DropdownMenuItem>
            ) : notifications.length === 0 ? (
              <DropdownMenuItem disabled>No notifications yet.</DropdownMenuItem>
            ) : (
              notifications.map((notification) => (
                <DropdownMenuItem
                  key={notification.id}
                  className="flex-col items-start gap-0.5 py-2"
                  onSelect={() => {
                    if (!notification.read) markRead.mutate(notification.id);
                  }}
                >
                  <span className="flex w-full items-center gap-2 text-sm font-medium">
                    <span
                      className={`size-2 shrink-0 rounded-full ${notification.read ? "bg-muted-foreground/30" : "bg-moderate"}`}
                      aria-hidden="true"
                    />
                    {notification.title}
                  </span>
                  <span className="pl-4 text-xs text-muted-foreground">
                    {notification.body} · {timeAgo(notification.createdAt)}
                  </span>
                </DropdownMenuItem>
              ))
            )}
          </DropdownMenuContent>
        </DropdownMenu>

        <Button
          variant="ghost"
          size="icon"
          className="hidden text-navy-foreground hover:bg-navy-2 sm:inline-flex"
          aria-label="Help"
          asChild
        >
          <Link to="/admin/audit">
            <CircleHelp className="size-5" />
          </Link>
        </Button>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              className="hidden gap-1 px-2 text-navy-foreground hover:bg-navy-2 sm:inline-flex"
              aria-label={`Language: ${lang}`}
            >
              <Globe className="size-4" />
              <span className="text-xs">{lang}</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            {LANGUAGES.map((l) => (
              <DropdownMenuItem key={l.code} onSelect={() => setLang(l.label)}>
                {l.label}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" className="gap-2 px-2 text-navy-foreground hover:bg-navy-2">
              <span className="flex size-7 items-center justify-center rounded-full bg-white/15">
                <UserRound className="size-4" aria-hidden="true" />
              </span>
              <span className="hidden text-left leading-tight lg:block">
                <span className="block text-xs font-medium">Government Administrator</span>
                <span className="block text-[11px] text-navy-foreground/70">
                  Public Works Department
                </span>
              </span>
              <ChevronDown className="size-4" aria-hidden="true" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel>Government Administrator</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link to="/citizen">Switch to citizen view</Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link to="/contractor">Switch to contractor view</Link>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              onSelect={() => {
                void logout().then(() => navigate({ to: "/login" }));
              }}
            >
              <LogOut className="size-4" aria-hidden="true" />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
