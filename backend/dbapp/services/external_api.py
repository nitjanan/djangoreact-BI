"""เรียก API ของระบบ webstock / webweight (JWT แบบเดียวกัน) — ย้ายมาจาก views.py เดิม"""

import logging

import requests
from rest_framework.exceptions import APIException

from dbapp.models import BaseAPI

logger = logging.getLogger(__name__)

TIMEOUT = 10  # ขอ/ต่ออายุ token
# ดึงข้อมูล: (เชื่อมต่อ, รอคำตอบ) — ต่อไม่ติดรู้ใน 10 วิ แต่รอคำตอบได้นาน
# เพราะ API บางตัวช้า เช่น ใบจ่ายอะไหล่ทั้งปี ~6 วิ และนานขึ้นเรื่อยๆ เมื่อข้อมูลในปีเพิ่ม
DATA_TIMEOUT = (10, 60)


class WebstockNotConfigured(APIException):
    """ยังไม่ได้ตั้งค่า BaseAPI ของ webstock -> ปุ่มอัปเดตแสดงข้อความนี้แทน error 500"""

    status_code = 503
    default_code = "webstock_not_configured"
    default_detail = (
        'ยังไม่ได้ตั้งค่าการเชื่อมต่อ webstock: เพิ่ม Base API ชื่อ "webstock" (URL, ชื่อผู้ใช้, รหัสผ่าน) ในหน้า Admin'
    )


class WebweightNotConfigured(APIException):
    """ยังไม่ได้ตั้งค่า BaseAPI ของ webweight (ข้อมูลปฏิบัติงานการผลิตของโรงโม่)"""

    status_code = 503
    default_code = "webweight_not_configured"
    default_detail = (
        "ยังไม่ได้ตั้งค่าการเชื่อมต่อ webweight: "
        'เพิ่ม Base API ชื่อ "webweight" (URL, ชื่อผู้ใช้, รหัสผ่าน) ในหน้า Admin'
    )


WEBSTOCK = "webstock"
WEBWEIGHT = "webweight"
NOT_CONFIGURED = {WEBSTOCK: WebstockNotConfigured, WEBWEIGHT: WebweightNotConfigured}


def get_base_api(apiname=WEBSTOCK):
    # query เมื่อเรียกใช้งานจริง (ไม่ cache ตอน import)
    try:
        return BaseAPI.objects.get(apiname=apiname)
    except BaseAPI.DoesNotExist:
        raise NOT_CONFIGURED[apiname] from None


def get_base_url(apiname=WEBSTOCK):
    # ตัด / ท้าย URL ที่กรอกใน Admin ทิ้ง ไม่งั้นต่อ path แล้วได้ "//jwt/create/" (404)
    return get_base_api(apiname).url.rstrip("/")


def get_jwt_token(base_url=None, apiname=WEBSTOCK):
    api = get_base_api(apiname)
    res = requests.post(
        f"{(base_url or api.url).rstrip('/')}/jwt/create/",
        json={"username": api.username, "password": api.password},
        timeout=TIMEOUT,
    )
    res.raise_for_status()
    data = res.json()
    return data["access"], data["refresh"]


def refresh_token(refresh, base_url=None, apiname=WEBSTOCK):
    res = requests.post(
        f"{(base_url or get_base_url(apiname)).rstrip('/')}/jwt/refresh/",
        json={"refresh": refresh},
        timeout=TIMEOUT,
    )
    res.raise_for_status()
    return res.json()["access"]


def get_api_data(api_url, base_url=None, apiname=WEBSTOCK):
    """GET ข้อมูลที่ต้องใช้ JWT รองรับ pagination แบบ DRF (results/next)

    base_url: ขอ token จากเซิร์ฟเวอร์เดียวกับ api_url (None = ใช้ BaseAPI)
    apiname: BaseAPI ตัวไหน (webstock / webweight) ใช้ทั้ง URL และชื่อผู้ใช้/รหัสผ่าน
    คืนค่า [] เมื่อเกิด error (เหมือนเดิม) เพื่อไม่ให้ลบข้อมูลเก่าทิ้ง
    """
    try:
        access, refresh = get_jwt_token(base_url, apiname)
        headers = {"Authorization": f"Bearer {access}"}

        all_results = []
        next_url = api_url

        while next_url:
            res = requests.get(next_url, headers=headers, timeout=DATA_TIMEOUT)

            if res.status_code == 401:  # token หมดอายุ
                headers = {"Authorization": f"Bearer {refresh_token(refresh, base_url, apiname)}"}
                res = requests.get(next_url, headers=headers, timeout=DATA_TIMEOUT)

            res.raise_for_status()
            data = res.json()

            if isinstance(data, dict) and "results" in data:
                all_results.extend(data["results"])
                next_url = data["next"]
            else:
                return data

        return all_results

    except Exception:
        logger.exception("%s API error: %s", apiname, api_url)
        return []
