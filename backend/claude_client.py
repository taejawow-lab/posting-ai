"""
Claude API 클라이언트 — 포스팅AI 전용
소상공인 한국어 포스팅 3종 생성 (인스타/스마트스토어/블로그)
프롬프트 캐싱 적용으로 비용 최적화
"""

import os
from typing import Optional
import anthropic
from dotenv import load_dotenv

load_dotenv()

# 캐싱 가능한 시스템 프롬프트 (1024 토큰 이상 충족)
SYSTEM_PROMPT = """당신은 한국 소상공인 전문 SNS 마케팅 카피라이터입니다.

## 역할과 전문성
- 인스타그램, 스마트스토어, 네이버 블로그에 특화된 한국어 마케팅 문구 전문가
- 실제 구매 전환율을 높이는 카피라이팅 기법 보유
- 한국 소비자 심리와 구매 패턴을 깊이 이해
- 감성적이고 공감 가는 한국어 표현에 능숙

## 인스타그램 캡션 작성 규칙
1. 첫 줄에 시선을 끄는 강렬한 후크 문장 (이모지 적극 활용)
2. 2~4줄 감성적 제품 설명 (구체적 혜택 강조)
3. 구매 유도 CTA (예: "링크 바이오 클릭!", "DM 주세요~", "지금 구매하러 go!")
4. 관련 해시태그 30개 (인기 해시태그 + 틈새 해시태그 균형)
5. 해시태그는 본문 뒤에 구분선(⁣) 이후 배치
6. 전체 길이: 300~500자 내외 (캡션) + 해시태그

## 스마트스토어 상품 상세 설명 작성 규칙
1. 구매 결정을 촉진하는 상단 요약 (★ 포인트 3개)
2. 상품 특징/장점 상세 설명 (불릿 포인트 활용)
3. 사용 방법 또는 활용 예시
4. 배송/교환/반품 안내 문구
5. 신뢰감을 주는 표현 활용 ("고객 만족 보장", "정품 인증" 등)
6. HTML 태그 없이 텍스트로만 작성
7. 전체 길이: 500~800자

## 네이버 블로그 포스트 작성 규칙
1. SEO 최적화 제목 (상품명 + 키워드 자연스럽게 포함)
2. 도입부: 독자의 고민/니즈 공감 (2~3문장)
3. 본문: 소제목(##) 3~4개로 구성
   - 상품 특징 및 장점
   - 실제 사용 후기 형식의 체험 묘사
   - 구매 시 알아야 할 정보 (가격, 구매처 등)
4. 마무리: 추천 메시지 + CTA
5. 전체 길이: 800~1200자
6. 마크다운 형식으로 작성 (## 소제목, **강조** 등)

## 톤앤매너 가이드
- 친근함: 반말 섞인 친근한 어투, 이모지 많이, 공감 표현 풍부
- 전문성: 정중한 존댓말, 데이터/수치 강조, 신뢰감 표현
- 유머러스: 재치 있는 표현, 위트 있는 비유, 가벼운 개그 요소

## 절대 금지 사항
- 과장 광고 (허위 사실, 근거 없는 최고/최대 표현)
- 경쟁사 비방
- 저작권 침해 표현
- 너무 딱딱한 번역투 표현
"""

def create_client() -> anthropic.Anthropic:
    """Anthropic 클라이언트 생성"""
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY 환경변수가 설정되지 않았습니다.")
    return anthropic.Anthropic(api_key=api_key)


def generate_instagram_caption(
    client: anthropic.Anthropic,
    product_name: str,
    description: str,
    tone: str = "친근함"
) -> str:
    """인스타그램 캡션 + 해시태그 30개 생성"""
    user_prompt = f"""다음 상품에 대한 인스타그램 캡션과 해시태그를 작성해주세요.

상품명: {product_name}
상품 설명: {description}
톤앤매너: {tone}

요구사항:
- 캡션 본문 (이모지 적극 활용, 300~500자)
- 해시태그 30개 (# 포함, 구분선 ——— 이후 배치)
- 마지막에 CTA 포함

지금 바로 작성해주세요."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1500,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"}
            }
        ],
        messages=[
            {"role": "user", "content": user_prompt}
        ]
    )
    return message.content[0].text


def generate_smartstore_description(
    client: anthropic.Anthropic,
    product_name: str,
    description: str,
    tone: str = "전문성"
) -> str:
    """스마트스토어 상품 상세 설명 생성"""
    user_prompt = f"""다음 상품에 대한 스마트스토어 상품 상세 설명을 작성해주세요.

상품명: {product_name}
상품 설명: {description}
톤앤매너: {tone}

요구사항:
- ★ 핵심 포인트 3개로 시작
- 상품 특징/장점 상세 (불릿 포인트)
- 사용 방법 또는 활용 예시
- 배송/교환/반품 안내
- 500~800자 분량

지금 바로 작성해주세요."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1500,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"}
            }
        ],
        messages=[
            {"role": "user", "content": user_prompt}
        ]
    )
    return message.content[0].text


def generate_blog_post(
    client: anthropic.Anthropic,
    product_name: str,
    description: str,
    tone: str = "친근함"
) -> str:
    """네이버 블로그 포스트 초안 생성"""
    user_prompt = f"""다음 상품에 대한 네이버 블로그 포스트 초안을 작성해주세요.

상품명: {product_name}
상품 설명: {description}
톤앤매너: {tone}

요구사항:
- SEO 최적화 제목 포함
- 마크다운 형식 (## 소제목 3~4개)
- 도입부 → 상품 특징 → 체험 묘사 → 구매 정보 → 마무리
- 800~1200자 분량

지금 바로 작성해주세요."""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2000,
        system=[
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"}
            }
        ],
        messages=[
            {"role": "user", "content": user_prompt}
        ]
    )
    return message.content[0].text


def generate_all_posts(
    product_name: str,
    description: str,
    tone: str = "친근함",
    platform: Optional[str] = None
) -> dict:
    """
    3종 포스팅 동시 생성
    platform: 'instagram' | 'smartstore' | 'blog' | None (전체)
    """
    client = create_client()
    result = {}

    try:
        if platform is None or platform == "instagram":
            result["instagram"] = generate_instagram_caption(
                client, product_name, description, tone
            )

        if platform is None or platform == "smartstore":
            result["smartstore"] = generate_smartstore_description(
                client, product_name, description, tone
            )

        if platform is None or platform == "blog":
            result["blog"] = generate_blog_post(
                client, product_name, description, tone
            )

    except anthropic.APIConnectionError as e:
        raise RuntimeError(f"Claude API 연결 실패: {str(e)}")
    except anthropic.RateLimitError as e:
        raise RuntimeError(f"Claude API 요청 한도 초과: {str(e)}")
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude API 오류 (status {e.status_code}): {str(e)}")

    return result
