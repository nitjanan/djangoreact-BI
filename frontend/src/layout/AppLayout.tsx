import { ChevronsUpDown, Cog, Factory, LogOut, Minimize2, ReceiptText, Wrench } from 'lucide-react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'

import { useLogout } from '@/api/hooks'
import logo from '@/assets/stg-55-logo.png'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
} from '@/components/ui/sidebar'
import { Separator } from '@/components/ui/separator'
import { usePresentation } from '@/lib/presentation'

import { CompanyTabs } from './CompanyTabs'
import { useCurrentUser } from './RequireAuth'

// เมนูตามแท็บที่ admin เปิดให้ผู้ใช้เห็น (BaseVisible) — เพิ่มหน้าใหม่ที่นี่
const MENU = [
  // หน้าแรก: ค่าซ่อมบำรุงต่อแห่ง + บาท/ตัน (ยอดเบิกจาก Stock, ตันจากระบบชั่ง)
  { tab: 'Maintenance', label: 'Machine Maintenance', to: '/', icon: Cog },
  { tab: 'Maintenance', label: 'Maintenance', to: '/maintenance', icon: Wrench },
  { tab: 'Maintenance', label: 'Mills', to: '/mills', icon: Factory },
  // ยอด PO ของเหมือง: ผู้ใช้กลุ่มเดียวกับ Maintenance
  { tab: 'Maintenance', label: 'Mine PO Spend', to: '/po-spend', icon: ReceiptText },
]

export function AppLayout() {
  const me = useCurrentUser()
  const location = useLocation()
  const navigate = useNavigate()
  const logout = useLogout()
  const presenting = usePresentation()

  const menu = MENU.filter((m) => me.visible_tabs.some((t) => t.includes(m.tab)))
  const displayName =
    [me.user.first_name, me.user.last_name].filter(Boolean).join(' ') || me.user.username

  return (
    <SidebarProvider>
      <Sidebar collapsible="icon">
        <SidebarHeader>
          <SidebarMenu>
            <SidebarMenuItem>
              {/* โลโก้ครบรอบ 55 ปีในวงแหวนทอง (พับเมนู = เหลือแค่โลโก้) */}
              <SidebarMenuButton size="lg" asChild className="h-auto gap-3 py-2">
                <Link to="/">
                  <span className="flex size-12 shrink-0 items-center justify-center rounded-full bg-white p-0.5 ring-2 ring-amber-400 group-data-[collapsible=icon]:size-8 group-data-[collapsible=icon]:p-0 group-data-[collapsible=icon]:ring-1">
                    <img src={logo} alt="" className="size-full rounded-full" />
                  </span>
                  <span className="grid gap-1.5 leading-tight">
                    <span className="font-heading text-lg font-semibold text-white">
                      STG Dashboard
                    </span>
                    <span className="flex gap-1" aria-hidden>
                      <span className="h-1 w-2 rounded-full bg-amber-400" />
                      <span className="h-1 w-12 rounded-full bg-amber-400" />
                    </span>
                  </span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>

        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel className="text-plate-muted">เมนู</SidebarGroupLabel>
            <SidebarMenu>
              {menu.map((item) => (
                <SidebarMenuItem key={item.to}>
                  <SidebarMenuButton
                    asChild
                    isActive={location.pathname === item.to}
                    tooltip={item.label}
                    className="relative data-[active=true]:bg-sidebar-accent data-[active=true]:font-medium data-[active=true]:text-white data-[active=true]:before:absolute data-[active=true]:before:inset-y-1.5 data-[active=true]:before:left-0 data-[active=true]:before:w-1 data-[active=true]:before:rounded-full data-[active=true]:before:bg-signal"
                  >
                    <Link to={{ pathname: item.to, search: location.search }}>
                      <item.icon />
                      <span>{item.label}</span>
                    </Link>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroup>
        </SidebarContent>

        <SidebarFooter>
          <SidebarMenu>
            <SidebarMenuItem>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <SidebarMenuButton size="lg">
                    <Avatar className="size-8 rounded-md">
                      <AvatarFallback className="rounded-md bg-sidebar-accent font-heading text-white">
                        {displayName.slice(0, 1).toUpperCase()}
                      </AvatarFallback>
                    </Avatar>
                    <span className="grid flex-1 text-left text-sm leading-tight">
                      <span className="truncate font-medium text-white">{displayName}</span>
                      <span className="truncate text-xs text-plate-muted">
                        {me.user.email || me.user.username}
                      </span>
                    </span>
                    <ChevronsUpDown className="ml-auto size-4" />
                  </SidebarMenuButton>
                </DropdownMenuTrigger>
                <DropdownMenuContent side="top" align="start" className="w-56">
                  <DropdownMenuLabel>{me.user.username}</DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    onSelect={() =>
                      logout.mutate(undefined, {
                        onSettled: () => navigate('/login', { replace: true }),
                      })
                    }
                  >
                    <LogOut />
                    ออกจากระบบ
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarFooter>
      </Sidebar>

      <SidebarInset className="min-w-0">
        <header data-app-header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-3 border-b bg-card/95 px-4 backdrop-blur md:px-6">
          <SidebarTrigger className="-ml-1.5" aria-label="เปิด/ปิดเมนู" />
          <Separator orientation="vertical" className="data-[orientation=vertical]:h-5" />
          <CompanyTabs />
        </header>
        <Outlet />
        {/* โหมดนำเสนอค้างข้ามหน้า: ปุ่มออกอยู่ทุกหน้า */}
        {presenting.on && (
          <Button className="fixed right-4 bottom-4 z-50 shadow-lg" onClick={presenting.stop}>
            <Minimize2 />
            ออกจากโหมดนำเสนอ
          </Button>
        )}
      </SidebarInset>
    </SidebarProvider>
  )
}
