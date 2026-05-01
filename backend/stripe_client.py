"""
Stripe 결제 처리 클라이언트 — 포스팅AI
구독 체크아웃, 웹훅 처리, 플랜 조회
"""

import os
import stripe
from dotenv import load_dotenv

load_dotenv()

# Stripe 초기화
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

PLAN_PRICE_MAP = {
    "pro": os.getenv("STRIPE_PRO_PRICE_ID", ""),
    "business": os.getenv("STRIPE_BUSINESS_PRICE_ID", ""),
}

PLAN_NAMES = {
    "pro": "Pro ₩19,900/월",
    "business": "Business ₩49,900/월",
}


def create_checkout_session(
    user_id: str,
    user_email: str,
    plan: str,
    success_url: str,
    cancel_url: str,
) -> dict:
    """
    Stripe 구독 결제 체크아웃 세션 생성
    Returns: {url: str, session_id: str}
    """
    if plan not in PLAN_PRICE_MAP:
        raise ValueError(f"알 수 없는 플랜: {plan}. 가능한 플랜: pro, business")

    price_id = PLAN_PRICE_MAP[plan]
    if not price_id:
        raise ValueError(f"{plan} 플랜의 PRICE_ID가 설정되지 않았습니다.")

    try:
        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            mode="subscription",
            customer_email=user_email,
            line_items=[
                {
                    "price": price_id,
                    "quantity": 1,
                }
            ],
            success_url=success_url + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=cancel_url,
            metadata={
                "user_id": user_id,
                "plan": plan,
            },
            subscription_data={
                "metadata": {
                    "user_id": user_id,
                    "plan": plan,
                }
            },
            locale="ko",  # 한국어 결제 페이지
        )

        return {
            "url": session.url,
            "session_id": session.id,
        }

    except stripe.error.InvalidRequestError as e:
        raise RuntimeError(f"Stripe 요청 오류: {str(e)}")
    except stripe.error.AuthenticationError:
        raise RuntimeError("Stripe API 키가 올바르지 않습니다.")
    except stripe.error.StripeError as e:
        raise RuntimeError(f"Stripe 오류: {str(e)}")


def handle_webhook(payload: bytes, sig_header: str) -> dict:
    """
    Stripe 웹훅 이벤트 처리
    checkout.session.completed: 결제 완료 → 플랜 활성화
    customer.subscription.deleted: 구독 취소 → free 플랜으로 변경
    Returns: {event_type, user_id, plan, customer_email}
    """
    webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET")
    if not webhook_secret:
        raise ValueError("STRIPE_WEBHOOK_SECRET 환경변수가 설정되지 않았습니다.")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, webhook_secret
        )
    except ValueError:
        raise RuntimeError("잘못된 웹훅 페이로드")
    except stripe.error.SignatureVerificationError:
        raise RuntimeError("웹훅 서명 검증 실패")

    result = {"event_type": event["type"], "user_id": None, "plan": None, "customer_email": None}

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        metadata = session.get("metadata", {})
        result["user_id"] = metadata.get("user_id")
        result["plan"] = metadata.get("plan")
        result["customer_email"] = session.get("customer_email")
        result["subscription_id"] = session.get("subscription")

    elif event["type"] == "customer.subscription.deleted":
        subscription = event["data"]["object"]
        metadata = subscription.get("metadata", {})
        result["user_id"] = metadata.get("user_id")
        result["plan"] = "free"

    elif event["type"] == "invoice.payment_failed":
        invoice = event["data"]["object"]
        subscription_id = invoice.get("subscription")
        if subscription_id:
            sub = stripe.Subscription.retrieve(subscription_id)
            result["user_id"] = sub.metadata.get("user_id")
            result["plan"] = "payment_failed"

    return result


def get_customer_plan(customer_id: str) -> str:
    """
    Stripe customer_id로 현재 활성 구독 플랜 조회
    Returns: 'pro' | 'business' | 'free'
    """
    if not customer_id:
        return "free"

    try:
        subscriptions = stripe.Subscription.list(
            customer=customer_id,
            status="active",
            limit=1,
        )

        if not subscriptions.data:
            return "free"

        subscription = subscriptions.data[0]
        price_id = subscription["items"]["data"][0]["price"]["id"]

        if price_id == PLAN_PRICE_MAP.get("business"):
            return "business"
        elif price_id == PLAN_PRICE_MAP.get("pro"):
            return "pro"
        else:
            return "free"

    except stripe.error.StripeError:
        return "free"


def cancel_subscription(customer_id: str) -> bool:
    """
    구독 취소 (기간 만료 후 해지)
    Returns: True if cancelled
    """
    try:
        subscriptions = stripe.Subscription.list(
            customer=customer_id,
            status="active",
            limit=1,
        )

        if not subscriptions.data:
            return False

        subscription_id = subscriptions.data[0]["id"]
        stripe.Subscription.modify(
            subscription_id,
            cancel_at_period_end=True,
        )
        return True

    except stripe.error.StripeError as e:
        raise RuntimeError(f"구독 취소 실패: {str(e)}")
