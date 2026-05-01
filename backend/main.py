"""
포스팅AI — FastAPI 메인 서버
소상공인 SNS 포스팅 자동 생성 API
"""

import os
import logging
from typing import Optional
from fastapi import FastAPI, HTTPException, Request, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, field_validator
from dotenv import load_dotenv

from claude_client import generate_all_posts
from stripe_client import create_checkout_session, handle_webhook, cancel_subscription
from database import (
    check_and_increment_usage,
    get_usage,
    update_user_plan,
    update_plan_by_email,
    upsert_user,
    log_generation,
)

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="포스팅AI API",
    description="소상공인 SNS 포스팅 자동 생성 서비스",
    version="1.0.0",
)

# CORS 설정 (프론트엔드 연동)
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5021,https://posting-ai.taekm33.org").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5021")


# ──────────────────────────────────────────────
# 요청/응답 스키마
# ──────────────────────────────────────────────

class GenerateRequest(BaseModel):
    product_name: str
    description: str
    tone: str = "친근함"
    platform: Optional[str] = None  # None = 전체 생성
    user_id: str

    @field_validator("product_name")
    @classmethod
    def validate_product_name(cls, v):
        if not v.strip():
            raise ValueError("상품명을 입력해주세요.")
        if len(v) > 100:
            raise ValueError("상품명은 100자 이내로 입력해주세요.")
        return v.strip()

    @field_validator("description")
    @classmethod
    def validate_description(cls, v):
        if not v.strip():
            raise ValueError("상품 설명을 입력해주세요.")
        if len(v) > 2000:
            raise ValueError("상품 설명은 2000자 이내로 입력해주세요.")
        return v.strip()

    @field_validator("tone")
    @classmethod
    def validate_tone(cls, v):
        allowed = ["친근함", "전문성", "유머러스"]
        if v not in allowed:
            raise ValueError(f"톤은 {allowed} 중에서 선택해주세요.")
        return v

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, v):
        if v is not None:
            allowed = ["instagram", "smartstore", "blog"]
            if v not in allowed:
                raise ValueError(f"플랫폼은 {allowed} 중에서 선택해주세요.")
        return v


class CheckoutRequest(BaseModel):
    user_id: str
    user_email: EmailStr
    plan: str

    @field_validator("plan")
    @classmethod
    def validate_plan(cls, v):
        if v not in ["pro", "business"]:
            raise ValueError("플랜은 'pro' 또는 'business'여야 합니다.")
        return v


class RegisterRequest(BaseModel):
    user_id: str
    email: EmailStr


# ──────────────────────────────────────────────
# 헬스체크
# ──────────────────────────────────────────────

@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "포스팅AI", "version": "1.0.0"}


# ──────────────────────────────────────────────
# 인증
# ──────────────────────────────────────────────

@app.post("/auth/register")
async def register_user(req: RegisterRequest):
    """
    Supabase Auth 회원가입 후 users 테이블에 등록
    (Supabase Auth 자체 회원가입은 프론트에서 처리, 여기선 DB 동기화)
    """
    try:
        user = upsert_user(req.user_id, req.email)
        return {
            "success": True,
            "user_id": user["id"],
            "email": user["email"],
            "plan": user["plan"],
        }
    except Exception as e:
        logger.error(f"회원가입 오류: {e}")
        raise HTTPException(status_code=500, detail=f"회원가입 처리 중 오류가 발생했습니다: {str(e)}")


# ──────────────────────────────────────────────
# 포스팅 생성 (핵심 기능)
# ──────────────────────────────────────────────

@app.post("/generate")
async def generate_posting(req: GenerateRequest):
    """
    SNS 포스팅 3종 자동 생성
    - 사용량 체크 (free: 5회/월, pro: 200회/월, business: 1000회/월)
    - Claude API 호출 (프롬프트 캐싱 적용)
    - 결과 반환 {instagram, smartstore, blog}
    """
    # 1. 사용량 체크 + 증가
    try:
        usage = check_and_increment_usage(req.user_id)
    except ValueError as e:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "usage_limit_exceeded",
                "message": str(e),
                "upgrade_url": f"{FRONTEND_URL}/pricing",
            }
        )
    except Exception as e:
        logger.error(f"사용량 체크 오류 (user_id={req.user_id}): {e}")
        raise HTTPException(status_code=500, detail="사용량 확인 중 오류가 발생했습니다.")

    # 2. Claude API로 포스팅 생성
    try:
        result = generate_all_posts(
            product_name=req.product_name,
            description=req.description,
            tone=req.tone,
            platform=req.platform,
        )

        # 생성 성공 로그
        log_generation(req.user_id, req.product_name, req.platform or "all", True)

        return {
            "success": True,
            "data": result,
            "usage": {
                "used": usage["usage_count"],
                "limit": usage["plan_limit"],
                "remaining": usage["remaining"],
                "plan": usage.get("plan", "free"),
            },
        }

    except RuntimeError as e:
        # Claude API 오류 시 사용량 차감 취소는 복잡하므로 로그만 기록
        log_generation(req.user_id, req.product_name, req.platform or "all", False)
        logger.error(f"포스팅 생성 오류 (user_id={req.user_id}): {e}")

        if "요청 한도 초과" in str(e):
            raise HTTPException(status_code=503, detail="잠시 후 다시 시도해주세요. (AI 서버 과부하)")
        raise HTTPException(status_code=502, detail=f"포스팅 생성 중 오류가 발생했습니다: {str(e)}")

    except Exception as e:
        logger.exception(f"예상치 못한 오류 (user_id={req.user_id}): {e}")
        raise HTTPException(status_code=500, detail="서버 내부 오류가 발생했습니다.")


# ──────────────────────────────────────────────
# 사용량 조회
# ──────────────────────────────────────────────

@app.get("/user/usage")
async def get_user_usage(user_id: str):
    """현재 사용량 조회"""
    try:
        usage = get_usage(user_id)
        return {
            "success": True,
            "usage": usage,
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"사용량 조회 오류: {e}")
        raise HTTPException(status_code=500, detail="사용량 조회 중 오류가 발생했습니다.")


# ──────────────────────────────────────────────
# Stripe 결제
# ──────────────────────────────────────────────

@app.post("/stripe/checkout")
async def create_stripe_checkout(req: CheckoutRequest):
    """Stripe 구독 결제 링크 생성"""
    try:
        session = create_checkout_session(
            user_id=req.user_id,
            user_email=req.user_email,
            plan=req.plan,
            success_url=f"{FRONTEND_URL}/payment/success",
            cancel_url=f"{FRONTEND_URL}/pricing",
        )
        return {"success": True, "checkout_url": session["url"]}

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        logger.error(f"Stripe 체크아웃 오류: {e}")
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/stripe/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None, alias="stripe-signature"),
):
    """
    Stripe 웹훅 처리
    - checkout.session.completed → 플랜 활성화
    - customer.subscription.deleted → free 전환
    - invoice.payment_failed → 결제 실패 처리
    """
    if not stripe_signature:
        raise HTTPException(status_code=400, detail="Stripe-Signature 헤더가 없습니다.")

    payload = await request.body()

    try:
        event = handle_webhook(payload, stripe_signature)
    except RuntimeError as e:
        logger.warning(f"웹훅 처리 실패: {e}")
        raise HTTPException(status_code=400, detail=str(e))

    event_type = event.get("event_type")
    user_id = event.get("user_id")
    plan = event.get("plan")
    customer_email = event.get("customer_email")

    try:
        if event_type == "checkout.session.completed" and user_id and plan:
            update_user_plan(user_id, plan)
            logger.info(f"플랜 활성화: user_id={user_id}, plan={plan}")

        elif event_type == "customer.subscription.deleted" and user_id:
            update_user_plan(user_id, "free")
            logger.info(f"플랜 해지 → free: user_id={user_id}")

        elif event_type == "invoice.payment_failed" and customer_email:
            # 이메일로 사용자 찾아서 처리
            update_plan_by_email(customer_email, "free")
            logger.warning(f"결제 실패 → free: email={customer_email}")

    except Exception as e:
        logger.error(f"웹훅 DB 처리 오류: {e}")
        # 웹훅은 200 반환해야 Stripe가 재시도하지 않음
        # 하지만 DB 오류는 재시도가 필요하므로 500 반환
        raise HTTPException(status_code=500, detail="DB 처리 오류")

    return {"received": True}


@app.post("/stripe/cancel")
async def cancel_user_subscription(user_id: str, stripe_customer_id: str):
    """구독 취소 (기간 만료 후 해지)"""
    try:
        success = cancel_subscription(stripe_customer_id)
        if success:
            return {"success": True, "message": "구독이 기간 만료 후 해지됩니다."}
        return {"success": False, "message": "활성 구독을 찾을 수 없습니다."}
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ──────────────────────────────────────────────
# 전역 에러 핸들러
# ──────────────────────────────────────────────

@app.exception_handler(422)
async def validation_exception_handler(request: Request, exc):
    return JSONResponse(
        status_code=422,
        content={"error": "validation_error", "detail": exc.errors() if hasattr(exc, 'errors') else str(exc)},
    )


@app.exception_handler(500)
async def internal_error_handler(request: Request, exc: Exception):
    logger.exception(f"내부 서버 오류: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": "internal_server_error", "message": "서버 내부 오류가 발생했습니다."},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
