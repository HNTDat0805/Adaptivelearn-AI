import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { AdminSidebar } from "./AdminSidebar"

interface AdminMobileDrawerProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  pathname: string
}

/** Mobile overlay drawer rendering Admin navigation links on compact viewports. */
export function AdminMobileDrawer({
  open,
  onOpenChange,
  pathname,
}: AdminMobileDrawerProps) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="left"
        id="admin-mobile-drawer"
        data-testid="admin-mobile-drawer"
        className="w-72 max-w-[85vw] p-0 bg-[#0f172a] border-r border-slate-800 text-slate-100 gap-0"
      >
        <SheetHeader className="sr-only">
          <SheetTitle>Điều hướng Quản trị Hệ thống</SheetTitle>
          <SheetDescription>
            Danh mục trang quản trị AdaptiveLearn AI
          </SheetDescription>
        </SheetHeader>
        <AdminSidebar
          pathname={pathname}
          collapsed={false}
          onNavigate={() => onOpenChange(false)}
          className="w-full"
        />
      </SheetContent>
    </Sheet>
  )
}
