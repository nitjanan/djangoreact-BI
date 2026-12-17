import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Suspense, lazy } from 'react'
import { Navigate, RouterProvider, createBrowserRouter, useLocation } from 'react-router'

import { Toaster } from '@/components/ui/sonner'
import { TooltipProvider } from '@/components/ui/tooltip'
import { AppLayout } from '@/layout/AppLayout'
import { RequireAuth } from '@/layout/RequireAuth'
import { AutoLoginPage } from '@/pages/auth/AutoLoginPage'
import { ForgotPasswordPage } from '@/pages/auth/ForgotPasswordPage'
import { LoginPage } from '@/pages/auth/LoginPage'
import { ResetPasswordPage } from '@/pages/auth/ResetPasswordPage'
const DashboardPage = lazy(() => import('@/pages/dashboard/DashboardPage'))
const CarHistoryPage = lazy(() => import('@/pages/car/CarHistoryPage'))
const PoSpendPage = lazy(() => import('@/pages/po-spend/PoSpendPage'))
const MillsPage = lazy(() => import('@/pages/mills/MillsPage'))
const MachineMaintenancePage = lazy(() => import('@/pages/machine-maintenance/MachineMaintenancePage'))

/** ที่อยู่เดิมของ Machine Maintenance (bookmark) -> หน้าแรก พร้อมตัวกรองเดิม */
function OldMachineMaintenance() {
  const { search } = useLocation()
  return <Navigate to={`/${search}`} replace />
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { refetchOnWindowFocus: false, retry: 1 },
  },
})

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  // ลิงก์ในอีเมล reset password (backend: FRONTEND_URL/reset-password/<uid>/<token>)
  { path: '/reset-password/:uid/:token', element: <ResetPasswordPage /> },
  // ลิงก์ในอีเมลรายงาน (backend: dbapp/reports/login_link.py)
  { path: '/auto-login', element: <AutoLoginPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [
          {
            // หน้าแรก: ค่าซ่อมบำรุงต่อแห่ง/เครื่องจักร + บาท/ตัน (webstock + webweight) /?company=&year=
            index: true,
            element: (
              <Suspense>
                <MachineMaintenancePage />
              </Suspense>
            ),
          },
          {
            // ค่าซ่อม/น้ำมัน/ชั่วโมงงานรายแผนก (หน้า Maintenance เดิมที่เคยเป็นหน้าแรก)
            path: 'maintenance',
            element: (
              <Suspense>
                <DashboardPage />
              </Suspense>
            ),
          },
          {
            // ยอด PO ของแต่ละเหมือง (ข้อมูลสรุปจาก Stock): /po-spend?company=&year=
            path: 'po-spend',
            element: (
              <Suspense>
                <PoSpendPage />
              </Suspense>
            ),
          },
          {
            // โรงโม่: ยอดผลิต (webweight) เทียบค่าซ่อม /mills?company=&year=
            path: 'mills',
            element: (
              <Suspense>
                <MillsPage />
              </Suspense>
            ),
          },
          { path: 'machine-maintenance', element: <OldMachineMaintenance /> },
          {
            // ประวัติรถรายคัน: /car/<car_id>?company=<branch_company_id>
            path: 'car/:carId',
            element: (
              <Suspense>
                <CarHistoryPage />
              </Suspense>
            ),
          },
        ],
      },
    ],
  },
  { path: '*', element: <Navigate to="/" replace /> },
])

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <RouterProvider router={router} />
        <Toaster richColors position="top-right" />
      </TooltipProvider>
    </QueryClientProvider>
  )
}
