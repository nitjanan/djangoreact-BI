import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError, api, unwrap } from './client'
import type { paths } from './schema'

export type DashboardQuery = NonNullable<paths['/api/dashboard/']['get']['parameters']['query']>

export const queryKeys = {
  me: ['me'] as const,
  dashboard: (q: DashboardQuery) => ['dashboard', q] as const,
  carDepartments: ['car-departments'] as const,
}

/** ข้อมูลผู้ใช้ที่ login อยู่ — null = ยังไม่ได้ login */
export function useMe() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: async () => {
      try {
        return await unwrap(api.GET('/api/me/'))
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) return null
        throw err
      }
    },
    staleTime: 5 * 60_000,
    retry: false,
  })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { username: string; password: string }) =>
      unwrap(api.POST('/api/auth/login/', { body })),
    onSuccess: (me) => {
      qc.clear()
      qc.setQueryData(queryKeys.me, me)
    },
  })
}

/** เข้าสู่ระบบจากลิงก์ในอีเมลรายงาน (token ใช้ได้ครั้งเดียว) */
export function useReportLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (token: string) => unwrap(api.POST('/api/auth/report-login/', { body: { token } })),
    onSuccess: (me) => {
      qc.clear()
      qc.setQueryData(queryKeys.me, me)
    },
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/auth/logout/')),
    onSettled: () => {
      qc.clear()
      qc.setQueryData(queryKeys.me, null)
    },
  })
}

export function usePasswordReset() {
  return useMutation({
    mutationFn: (body: { email: string }) =>
      unwrap(api.POST('/api/auth/password-reset/', { body })),
  })
}

export function usePasswordResetConfirm() {
  return useMutation({
    mutationFn: (body: { uid: string; token: string; new_password: string }) =>
      unwrap(api.POST('/api/auth/password-reset/confirm/', { body })),
  })
}

export function useCarDepartments() {
  return useQuery({
    queryKey: queryKeys.carDepartments,
    queryFn: () => unwrap(api.GET('/api/car-departments/')),
    staleTime: 60 * 60_000,
  })
}

export function useDashboard(query: DashboardQuery | null) {
  return useQuery({
    queryKey: queryKeys.dashboard(query ?? ({} as DashboardQuery)),
    queryFn: () => unwrap(api.GET('/api/dashboard/', { params: { query: query! } })),
    enabled: query !== null,
    // เปลี่ยนตัวกรองแล้วยังแสดงข้อมูลเดิมระหว่างโหลด (ไม่กระพริบเป็นหน้าว่าง)
    placeholderData: keepPreviousData,
  })
}

/** ประวัติรถรายคัน (หน้า /car/:carId?company=<branch_company_id>) */
export type MillsQuery = NonNullable<paths['/api/mills/']['get']['parameters']['query']>

/** หน้าโรงโม่: ยอดผลิต (webweight) + ค่าซ่อม + เวลาที่เสีย */
export function useMills(query: MillsQuery | null) {
  return useQuery({
    queryKey: ['mills', query] as const,
    queryFn: () => unwrap(api.GET('/api/mills/', { params: { query: query! } })),
    enabled: query !== null,
    placeholderData: keepPreviousData,
  })
}

export function useCarHistory(carId: number, branchCompanyId: string | null) {
  return useQuery({
    queryKey: ['car-history', carId, branchCompanyId] as const,
    queryFn: () =>
      unwrap(
        api.GET('/api/car-history/{car_id}/', {
          params: { path: { car_id: carId }, query: { branch_company_id: branchCompanyId! } },
        }),
      ),
    enabled: Number.isFinite(carId) && branchCompanyId !== null,
  })
}

/** ปุ่ม "อัปเดต webweight" (เฉพาะ superuser) — ดึงข้อมูลผลิตทั้งหมดตั้งแต่ 1 ม.ค. 2026 แล้วโหลดใหม่ */
export function useSyncWebweight() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/sync/webweight/')),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['mills'] })
    },
  })
}

/** ปุ่ม "อัปเดต webstock" หน้า Maintenance (เฉพาะ superuser) — ดึงจาก webstock (รวมยอด PO) แล้วโหลด Maintenance และ Mine PO Spend ใหม่ */
export function useSyncAll() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/sync/')),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      qc.invalidateQueries({ queryKey: ['po-spend'] })
    },
  })
}

/** ปุ่ม "ส่งรายงานเดือนนี้" (เฉพาะ superuser) — ส่ง PDF สรุปเดือนนี้ (วันที่ 1 ถึงวันนี้) ให้ผู้รับรายเดือนใน Admin */
export function useSendMonthlyReport() {
  return useMutation({
    mutationFn: () => unwrap(api.POST('/api/reports/monthly/send/')),
  })
}

/** ข้อมูลหน้า Mine PO Spend (backend: dbapp/services/po_spend.py) */
export type PoSpendType = { code: string; name: string; is_oil: boolean }
export type PoSpendDriver = {
  month: number
  tag: string
  code: string
  amount: number
  usual: number
  product?: string
  product_amount?: number
}
export type PoSpendBands = { cnt: number[]; val: number[] }
export type PoSpendMine = {
  code: string
  name: string
  types: Record<string, number[]>
  litres: number[]
  po: { oil: number[]; non: number[] }
  bands: { oil: PoSpendBands; non: PoSpendBands }
  machines: number[]
  drivers: PoSpendDriver[]
  nf_med: number
  /** จำนวนเดือนที่ใช้หาค่าปกติ (น้อยกว่า 3 = ข้อมูลไม่พอ ไม่มีแท็กยอดพุ่ง) */
  baseline_months: number
  total: number
}
export type PoSpendInsight = {
  severity: 'high' | 'medium' | 'good' | 'info'
  title: string
  detail: string
  hint: string
  /** ตัวเลขเด่นสั้น ๆ เช่น "7.52 ล้าน", "+8%" */
  value: string
  /** สิ่งที่ตัวเลขเทียบ เช่น "ปกติ 0.26 ล้าน" */
  value_note: string
  mine: string | null
  section: string | null
}
export type PoSpend = {
  year: number
  years: number[]
  /** ช่วงเดือนที่แสดง (1-12) และเดือนล่าสุดที่มีของปีนั้น */
  month_from: number
  month_to: number
  last_month: number
  months: string[]
  partial_month: boolean
  types: PoSpendType[]
  mines: PoSpendMine[]
  market: (number | null)[]
  /** เวลาอัปเดตข้อมูลจาก webstock ล่าสุด (ISO) */
  last_synced_at: string | null
  insights: PoSpendInsight[]
  /** ข้อมูลไม่พอของแต่ละกราฟ {กราฟ: [ข้อความ]} */
  chart_warnings: Record<string, string[]>
}

export function usePoSpend(
  company: string | null,
  year: number | null,
  monthFrom: number | null = null,
  monthTo: number | null = null,
) {
  return useQuery({
    queryKey: ['po-spend', company, year, monthFrom, monthTo] as const,
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/po-spend/', {
          params: {
            query: {
              company: company!,
              ...(year ? { year } : {}),
              month_from: monthFrom,
              month_to: monthTo,
            },
          },
        }),
      )) as unknown as PoSpend,
    enabled: company !== null,
    placeholderData: keepPreviousData,
  })
}
