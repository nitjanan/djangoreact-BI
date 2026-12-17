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

// ---------------------------------------------------------- Machine Maintenance

export type IssueKindCode =
  | 'parts'
  | 'fuel'
  | 'service'
  | 'lube'
  | 'grease'
  /** วัตถุระเบิด (กลุ่ม BB-) ต้นทุนการผลิต ไม่นับเป็นค่าซ่อมบำรุง */
  | 'explosive'
export type BusinessCode = 'gypsum' | 'stone' | 'dolomite' | 'port' | 'transport'
export type MmMonth = {
  month: string
  maintenance: number
  tons: number
  baht_per_ton: number | null
  /** น้ำมันเชื้อเพลิง (บาท / ลิตร) และลิตร/ตันของเดือน */
  fuel: number
  fuel_litres: number
  litres_per_ton: number | null
}
/** โรงโม่ของ webweight ในแห่งหนึ่ง (id null = "ไม่ระบุโรงโม่": เครื่องที่ไม่ได้ผูก หรือผูกหลายโรง) */
export type MmCrusher = {
  id: string | null
  name: string
  tons: number | null
  /** ตาชั่งมีข้อมูลครบพอ (อย่างน้อย 80% ของวันผลิต) จึงคิดต่อตันได้ */
  scale_ok: boolean
  machines: number
  maintenance: number
  fuel_litres: number
  baht_per_ton: number | null
  litres_per_ton: number | null
}
export type MmSite = {
  id: string
  code: string
  name: string
  business: BusinessCode
  amounts: Record<IssueKindCode, number>
  /** ค่าซ่อมบำรุง = อะไหล่ + ค่าบริการ + หล่อลื่น + จารบี (ไม่รวมน้ำมันเชื้อเพลิง) */
  maintenance: number
  fuel_litres: number
  machines: number
  tons: number
  /** mill = ตาชั่งโรงโม่ (ยอดผลิต), sell = ตาชั่งขาย (ท่าเรือ) */
  ton_source: 'mill' | 'sell'
  /** null = ไม่มียอดผลิต หรือไม่มียอดเบิก */
  baht_per_ton: number | null
  /** ลิตรน้ำมันเชื้อเพลิง ÷ ตัน (null = ไม่มียอดผลิต หรือไม่ได้เติมน้ำมัน) */
  litres_per_ton: number | null
  /** ค่าซ่อมเครื่องกลุ่มโรงโม่แยกตามโรงโม่ที่ผูกไว้ (ว่าง = แห่งนี้ยังไม่ได้ผูกเครื่องกับโรงโม่) */
  crushers: MmCrusher[]
  /** เหมืองย่อยที่ข้อมูลรวมอยู่ในแห่งนี้ (เช่น เสี่ยอ้อในทุ่งใหญ่) แยกได้แค่ตัน */
  sub_sites: {
    name: string
    tons: number
    monthly: number[]
    /** ใบเบิกชุดของเหมืองย่อย (เช่น Oท วัตถุระเบิด) รวมอยู่ในยอดแห่งแม่แล้ว */
    doc_prefix: string
    doc_label: string
    doc_amount: number
  }[]
  monthly: MmMonth[]
}
export type MmBusiness = {
  code: BusinessCode
  name: string
  sites: number
  maintenance: number
  tons: number
  baht_per_ton: number | null
  fuel_litres: number
  litres_per_ton: number | null
}
/** กลุ่มเครื่องจักร (ตาม Mockup Machine Maintenance) เรียงตามลำดับของกลุ่ม */
export type MachineGroupOption = { id: number; code: string; name: string; color: string }

export type MmMachine = {
  car_id: number | null
  code: string
  name: string
  /** ไม่ผูกรถ (โรงซ่อม/ศูนย์ต้นทุน/รถที่ยังไม่ตั้งค่า) */
  is_cost_centre: boolean
  /** ชื่อกลุ่มเครื่องจักร (ตาม Mockup) */
  machine_group: string | null
  site_id: string
  site_code: string
  site_name: string
  maintenance: number
  fuel: number
  fuel_litres: number
  /** ค่าซ่อมของเครื่อง ÷ ตันผลิตของแห่ง (null = แห่งไม่มียอดผลิต) */
  baht_per_ton: number | null
  /** ลิตรของเครื่อง ÷ ตันผลิตของแห่ง */
  litres_per_ton: number | null
}
/** อันดับเครื่องจักรต้นทุนสูงของกลุ่มหนึ่ง (ไม่นับศูนย์ต้นทุน)
 * amount/per_ton = มุมมองค่าซ่อมบำรุง, litres/litres_per_ton = มุมมองน้ำมัน (เฉพาะเครื่องที่เติมน้ำมัน) */
export type MmRanking = {
  amount: MmMachine[]
  per_ton: MmMachine[]
  count: number
  litres: MmMachine[]
  litres_per_ton: MmMachine[]
  fuel_count: number
}
export type MachineMaintenance = {
  year: number
  years: number[]
  months: string[]
  month_from: number
  month_to: number
  last_month: number
  partial_month: boolean
  kinds: { code: IssueKindCode; name: string }[]
  machine_groups: MachineGroupOption[]
  machine_group: number | null
  /** ประเภทยานพาหนะของเครื่องที่มียอดในช่วงนี้ (ศูนย์ต้นทุนไม่มีประเภท) */
  car_types: { id: number; name: string }[]
  car_type: number | null
  totals: {
    amounts: Record<IssueKindCode, number>
    maintenance: number
    fuel_litres: number
    tons: number
    baht_per_ton: number | null
    litres_per_ton: number | null
  }
  businesses: MmBusiness[]
  sites: MmSite[]
  trend: ({ month: string } & Record<IssueKindCode, number>)[]
  /** crusher = กลุ่มเครื่องจักรโรงโม่, other = เครื่องจักรอื่น */
  top_machines: { crusher: MmRanking; other: MmRanking }
  latest_month: string | null
  last_synced: string | null
}

export function useMachineMaintenance(
  company: string | null,
  year: number | null,
  monthFrom: number | null,
  monthTo: number | null,
  groupId: number | null,
  carType: number | null = null,
) {
  return useQuery({
    queryKey: ['machine-maintenance', company, year, monthFrom, monthTo, groupId, carType] as const,
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/machine-maintenance/', {
          params: {
            query: {
              company: company!,
              ...(year ? { year } : {}),
              month_from: monthFrom,
              month_to: monthTo,
              machine_group: groupId,
              car_type: carType,
            },
          },
        }),
      )) as unknown as MachineMaintenance,
    enabled: company !== null,
    placeholderData: keepPreviousData,
  })
}

/** ยอดเบิกต่อเครื่อง/ศูนย์ต้นทุน (หน้าต่างรายละเอียด Machine Maintenance) */
export type MmMachineRow = {
  site_id: string
  car_id: number | null
  remark: string
  machine_group_id: number | null
  code: string
  name: string
  is_cost_centre: boolean
  /** เฉพาะหมวดที่มียอด */
  amounts: Partial<Record<IssueKindCode, number>>
  fuel_litres: number
}
export type MmMachines = {
  machines: MmMachineRow[]
  /** จำนวนเครื่องต่อแห่ง/กลุ่มเครื่องจักร: เครื่องที่มีเอกสารที่แห่งนั้นใน 12 เดือนก่อนสิ้นช่วงที่ดู */
  /** count = ทะเบียนเครื่องทั้งหมด, rented = เครื่องเช่าในจำนวนนั้น */
  fleet: { site_id: string; machine_group_id: number | null; count: number; rented: number }[]
  machine_groups: MachineGroupOption[]
}

export function useMmMachines(
  company: string | null,
  year: number | null,
  monthFrom: number | null,
  monthTo: number | null,
  groupId: number | null,
  carType: number | null = null,
) {
  return useQuery({
    queryKey: [
      'machine-maintenance-machines',
      company,
      year,
      monthFrom,
      monthTo,
      groupId,
      carType,
    ] as const,
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/machine-maintenance/machines/', {
          params: {
            query: {
              company: company!,
              ...(year ? { year } : {}),
              month_from: monthFrom,
              month_to: monthTo,
              machine_group: groupId,
              car_type: carType,
            },
          },
        }),
      )) as unknown as MmMachines,
    enabled: company !== null,
    placeholderData: keepPreviousData,
  })
}

/** ทะเบียนข้อมูลเบิกพัสดุ: ยอดต่อเดือน/แห่ง/กลุ่มเครื่องจักร (machine_group_id null = ศูนย์ต้นทุน/ไม่ระบุกลุ่ม) */
export type MmRegistry = {
  months: string[]
  rows: {
    month: string
    site_id: string
    machine_group_id: number | null
    amounts: Partial<Record<IssueKindCode, number>>
    fuel_litres: number
    lines: number
  }[]
  machine_groups: MachineGroupOption[]
}

export function useMmRegistry(
  company: string | null,
  year: number | null,
  monthFrom: number | null,
  monthTo: number | null,
  carType: number | null = null,
) {
  return useQuery({
    queryKey: ['machine-maintenance-registry', company, year, monthFrom, monthTo, carType] as const,
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/machine-maintenance/registry/', {
          params: {
            query: {
              company: company!,
              ...(year ? { year } : {}),
              month_from: monthFrom,
              month_to: monthTo,
              car_type: carType,
            },
          },
        }),
      )) as unknown as MmRegistry,
    enabled: company !== null,
    placeholderData: keepPreviousData,
  })
}

export type MmRegistryLine = {
  date: string
  docnum: string
  car_id: number | null
  code: string
  name: string
  remark: string
  kind: IssueKindCode
  /** กลุ่มพัสดุ (รหัส 2 ตัว) และชื่อกลุ่ม */
  group: string
  group_name: string
  stkcod: string
  stkdes: string
  qty: number
  unit: string
  amount: number
}

/** บรรทัดใบเบิกของแห่งในเดือนหนึ่ง (groupId: null = ทุกกลุ่ม, 0 = ศูนย์ต้นทุน/ไม่ระบุกลุ่ม) */
export function useMmRegistryLines(
  key: { site: string; month: string; groupId: number | null; carType: number | null } | null,
) {
  return useQuery({
    queryKey: [
      'machine-maintenance-registry-lines',
      key?.site,
      key?.month,
      key?.groupId,
      key?.carType,
    ] as const,
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/machine-maintenance/registry/lines/', {
          params: {
            query: {
              site: key!.site,
              month: key!.month,
              machine_group: key!.groupId,
              car_type: key!.carType,
            },
          },
        }),
      )) as unknown as { lines: MmRegistryLine[] },
    enabled: key !== null,
  })
}

export type MachineReportLine = {
  date: string
  month: string
  docnum: string
  kind: IssueKindCode
  group: string
  group_name: string
  stkcod: string
  stkdes: string
  /** ข้อความในบรรทัดใบเบิก ถ้าต่างจากชื่อสินค้า */
  note: string
  qty: number
  unit: string
  amount: number
}
export type MachineReport = {
  site: { id: string; code: string; name: string }
  car: {
    id: number
    code: string
    name: string
    car_dep: string | null
    /** กลุ่มเครื่องจักร (ตาม Mockup) */
    machine_group: string | null
  } | null
  remark: string
  /** 12 เดือน "YYYY-MM" */
  months: string[]
  /** เดือนแรกที่มีข้อมูล เดือนก่อนหน้านี้แสดง "—" */
  data_start: string | null
  lines: MachineReportLine[]
  efficiency: MachineEfficiency
  /** ประวัติย้ายเครื่อง (null = ศูนย์ต้นทุน) */
  moves: MachineMoves | null
}

/** ลิตร/ชม. และลิตร/ตันของเครื่องในช่วงรายงาน (ตัน = ตันผลิตของแห่ง) */
export type MachineEfficiency = {
  litres: number
  /** null = ศูนย์ต้นทุน ไม่มีชั่วโมงทำงาน */
  hours: number | null
  tons: number
  /** ลิตร/ชม. = timed_litres ÷ timed_hours (เฉพาะเดือนที่มีทั้งชั่วโมงและน้ำมัน) */
  timed_litres: number
  timed_hours: number
  litres_per_hour: number | null
  /** ลิตร/ตัน = ton_litres ÷ ton_tons (เฉพาะเดือนที่มีทั้งตันและน้ำมัน) */
  ton_litres: number
  ton_tons: number
  litres_per_ton: number | null
  /** truck = ตันที่รถบรรทุกเอง (ตาชั่งผลิต) คู่กับน้ำมันของรถทุกแห่ง, site = ตันของแห่ง */
  ton_basis: 'truck' | 'site'
  hour_source: string | null
  ton_source: string
  monthly: {
    month: string
    litres: number
    hours: number | null
    tons: number
    ton_litres: number
  }[]
}

/** อนุมานรายเดือน: ตาชั่งผลิต (weigh) ก่อน ไม่มีใช้รายการเบิก/บันทึกชั่วโมง (stock) */
export type MachineMoves = {
  spans: {
    site_id: string
    site_code: string
    site_name: string
    first: string
    last: string
    sources: ('weigh' | 'stock')[]
  }[]
  registered: { site_id: string; site_name: string }[]
  /** ทะเบียนที่จับคู่ตาชั่งได้ (null = ไม่เคยขึ้นตาชั่งผลิต) */
  plate: string | null
}

export type MachineRef = { site: string; car: number | null; remark: string }

/** end = เดือนสุดท้าย (null = เดือนล่าสุดที่มีข้อมูล), start = เดือนแรก (null = 12 เดือนจนถึง end) */
export function useMachineReport(
  ref: MachineRef | null,
  end: string | null,
  start: string | null = null,
) {
  return useQuery({
    queryKey: ['machine-report', ref?.site, ref?.car, ref?.remark, end, start] as const,
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/machine-maintenance/machine-report/', {
          params: {
            query: {
              site: ref!.site,
              car: ref!.car,
              ...(ref!.car ? {} : { remark: ref!.remark }),
              end,
              start,
            },
          },
        }),
      )) as unknown as MachineReport,
    enabled: ref !== null,
  })
}

export type MaterialGroup = {
  code: string
  name: string
  amount: number
  sites: number
  items: number
}
export type MaterialItem = {
  stkcod: string
  stkdes: string
  unit: string
  units: number
  qty: number
  amount: number
  avg_price: number | null
  min_price: number | null
  max_price: number | null
  saving: number
  /** รหัสแห่งที่ใช้ */
  sites: string[]
}
export type Materials = {
  year: number
  months: string[]
  site_count: number
  groups: MaterialGroup[]
  group?: {
    code: string
    name: string
    amount: number
    monthly: { month: string; amount: number }[]
    sites: {
      id: string
      code: string
      name: string
      business: BusinessCode
      amount: number
      items: number
    }[]
    items: MaterialItem[]
  }
}

export function useMaterials(
  year: number | null,
  monthFrom: number | null,
  monthTo: number | null,
  group: string | null,
  carType: number | null = null,
) {
  return useQuery({
    queryKey: ['machine-maintenance-materials', year, monthFrom, monthTo, group, carType] as const,
    queryFn: async () =>
      (await unwrap(
        api.GET('/api/machine-maintenance/materials/', {
          params: {
            query: {
              ...(year ? { year } : {}),
              month_from: monthFrom,
              month_to: monthTo,
              ...(group === null ? {} : { group }),
              car_type: carType,
            },
          },
        }),
      )) as unknown as Materials,
    placeholderData: keepPreviousData,
  })
}
