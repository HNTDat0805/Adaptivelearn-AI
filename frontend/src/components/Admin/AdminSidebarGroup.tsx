import { Separator } from "@/components/ui/separator"
import { AdminSidebarItem } from "./AdminSidebarItem"
import { type AdminNavGroup, isAdminNavItemActive } from "./adminNavigation"

interface AdminSidebarGroupProps {
  group: AdminNavGroup
  pathname: string
  collapsed: boolean
  isFirst?: boolean
  onNavigate?: () => void
}

/** Grouped navigation section in the Admin sidebar. */
export function AdminSidebarGroup({
  group,
  pathname,
  collapsed,
  isFirst = false,
  onNavigate,
}: AdminSidebarGroupProps) {
  return (
    <div className="space-y-1">
      {collapsed ? (
        !isFirst && <Separator className="my-2 bg-slate-800" />
      ) : (
        <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          {group.label}
        </div>
      )}
      <div className="space-y-0.5">
        {group.items.map((item) => (
          <AdminSidebarItem
            key={item.id}
            item={item}
            active={isAdminNavItemActive(pathname, item)}
            collapsed={collapsed}
            onNavigate={onNavigate}
          />
        ))}
      </div>
    </div>
  )
}
