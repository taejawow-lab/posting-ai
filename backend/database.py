"""
Supabase 데이터베이스 연동 — 포스팅AI
사용자 관리, 사용량 체크, 플랜 업데이트
"""

import os
from datetime import datetime, timezone
from typing import Optional
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

# 플랜별 월 사용량 제한
PLAN_LIMITS = {
    "free": 5,
    "pro": 200,
    "business": 1000,
}


def get_supabase() -> Client:
    """Supabase 클라이언트 반환"""
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise ValueError("SUPABASE_URL 또는 SUPABASE_KEY 환경변수가 설정되지 않았습니다.")
    return create_client(url, key)


# ──────────────────────────────────────────────
# 사용자 관련
# ──────────────────────────────────────────────

def get_user_by_id(user_id: str) -> Optional[dict]:
    """user_id로 사용자 조회"""
    db = get_supabase()
    result = db.table("users").select("*").eq("id", user_id).single().execute()
    return result.data if result.data else None


def get_user_by_email(email: str) -> Optional[dict]:
    """이메일로 사용자 조회"""
    db = get_supabase()
    result = db.table("users").select("*").eq("email", email).single().execute()
    return result.data if result.data else None


def create_user(user_id: str, email: str) -> dict:
    """
    신규 사용자 등록
    Supabase Auth에서 user_id를 받아 users 테이블에 저장
    """
    db = get_supabase()
    now = datetime.now(timezone.utc).isoformat()

    user_data = {
        "id": user_id,
        "email": email,
        "plan": "free",
        "usage_count": 0,
        "usage_reset_at": now,
        "stripe_customer_id": None,
        "created_at": now,
        "updated_at": now,
    }

    result = db.table("users").insert(user_data).execute()
    if not result.data:
        raise RuntimeError(f"사용자 생성 실패: {email}")
    return result.data[0]


def upsert_user(user_id: str, email: str) -> dict:
    """
    사용자 조회 후 없으면 생성 (upsert)
    """
    existing = get_user_by_id(user_id)
    if existing:
        return existing
    return create_user(user_id, email)


# ──────────────────────────────────────────────
# 사용량 관련
# ──────────────────────────────────────────────

def get_usage(user_id: str) -> dict:
    """
    현재 사용량 조회
    Returns: {usage_count, plan_limit, plan, remaining}
    """
    user = get_user_by_id(user_id)
    if not user:
        raise ValueError(f"사용자를 찾을 수 없습니다: {user_id}")

    plan = user.get("plan", "free")
    usage_count = user.get("usage_count", 0)
    plan_limit = PLAN_LIMITS.get(plan, 5)

    return {
        "usage_count": usage_count,
        "plan_limit": plan_limit,
        "plan": plan,
        "remaining": max(0, plan_limit - usage_count),
    }


def check_and_increment_usage(user_id: str) -> dict:
    """
    사용량 확인 후 증가
    - free: 월 5회 제한
    - pro: 월 200회 제한
    - business: 월 1000회 제한
    Returns: {allowed: bool, usage_count, plan_limit, remaining}
    Raises: ValueError if limit exceeded
    """
    db = get_supabase()
    user = get_user_by_id(user_id)

    if not user:
        raise ValueError(f"사용자를 찾을 수 없습니다: {user_id}")

    plan = user.get("plan", "free")
    usage_count = user.get("usage_count", 0)
    plan_limit = PLAN_LIMITS.get(plan, 5)

    if usage_count >= plan_limit:
        remaining = 0
        if plan == "free":
            raise ValueError(
                f"무료 플랜 사용량 초과 (월 {plan_limit}회). "
                "Pro 플랜으로 업그레이드하면 월 200회 사용 가능합니다."
            )
        else:
            raise ValueError(
                f"{plan} 플랜 사용량 초과 (월 {plan_limit}회). "
                "플랜을 업그레이드해주세요."
            )

    # 사용량 증가
    new_count = usage_count + 1
    db.table("users").update({
        "usage_count": new_count,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }).eq("id", user_id).execute()

    return {
        "allowed": True,
        "usage_count": new_count,
        "plan_limit": plan_limit,
        "remaining": plan_limit - new_count,
    }


def reset_monthly_usage(user_id: str) -> bool:
    """월 사용량 초기화 (매월 1일 실행용)"""
    db = get_supabase()
    now = datetime.now(timezone.utc).isoformat()
    result = db.table("users").update({
        "usage_count": 0,
        "usage_reset_at": now,
        "updated_at": now,
    }).eq("id", user_id).execute()
    return bool(result.data)


# ──────────────────────────────────────────────
# 플랜 관련
# ──────────────────────────────────────────────

def update_user_plan(user_id: str, plan: str, stripe_customer_id: Optional[str] = None) -> dict:
    """
    사용자 플랜 업데이트
    plan: 'free' | 'pro' | 'business'
    """
    if plan not in PLAN_LIMITS:
        raise ValueError(f"알 수 없는 플랜: {plan}")

    db = get_supabase()
    update_data = {
        "plan": plan,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if stripe_customer_id:
        update_data["stripe_customer_id"] = stripe_customer_id

    result = db.table("users").update(update_data).eq("id", user_id).execute()
    if not result.data:
        raise RuntimeError(f"플랜 업데이트 실패: user_id={user_id}")
    return result.data[0]


def update_plan_by_email(email: str, plan: str, stripe_customer_id: Optional[str] = None) -> Optional[dict]:
    """이메일로 플랜 업데이트 (Stripe 웹훅용)"""
    user = get_user_by_email(email)
    if not user:
        return None
    return update_user_plan(user["id"], plan, stripe_customer_id)


# ──────────────────────────────────────────────
# 생성 이력 기록
# ──────────────────────────────────────────────

def log_generation(
    user_id: str,
    product_name: str,
    platform: str,
    success: bool,
) -> None:
    """포스팅 생성 이력 기록 (analytics용)"""
    try:
        db = get_supabase()
        db.table("generation_logs").insert({
            "user_id": user_id,
            "product_name": product_name[:100],  # 100자 제한
            "platform": platform,
            "success": success,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception:
        # 로그 저장 실패는 무시 (핵심 기능 중단 방지)
        pass
