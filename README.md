# 포스팅AI — 소상공인 SNS 마케팅 자동화

소상공인을 위한 AI 포스팅 자동 생성 SaaS. 상품명과 설명만 입력하면 인스타그램, 스마트스토어, 네이버 블로그 포스팅을 5초 만에 자동 생성합니다.

**PostingAI** is an AI-powered social media content generator for Korean small business owners. Input a product name and description to instantly generate Instagram captions, Smartstore product descriptions, and Naver blog posts.

---

## 기능 요약

- 인스타그램 캡션 + 해시태그 30개
- 스마트스토어 상품 상세 설명
- 네이버 블로그 포스트 초안 (SEO 최적화)
- 톤앤매너 3종: 친근함 / 전문성 / 유머러스
- 프롬프트 캐싱으로 Claude API 비용 최적화

## 가격 구조

| 플랜 | 가격 | 월 생성 횟수 |
|------|------|------------|
| Free | 무료 | 5회 |
| Pro | ₩19,900/월 | 200회 |
| Business | ₩49,900/월 | 1,000회 |

---

## 5분 내 실행 가이드

### 1. 사전 준비

```bash
# Docker & Docker Compose 설치 확인
docker --version
docker compose version

# 저장소 클론
git clone <repo-url>
cd posting-ai
```

### 2. 환경변수 설정

```bash
# .env 파일 생성
cp .env.example .env
```

`.env` 파일을 열어 필수 값 입력:

```
ANTHROPIC_API_KEY=sk-ant-...         # Claude API 키
SUPABASE_URL=https://...supabase.co  # Supabase 프로젝트 URL
SUPABASE_KEY=eyJ...                  # Supabase anon key
STRIPE_SECRET_KEY=sk_test_...        # Stripe 시크릿 키 (결제 시 필요)
```

API 키 발급:
- Claude API: https://console.anthropic.com
- Supabase: https://supabase.com → 프로젝트 생성 → Settings → API
- Stripe: https://dashboard.stripe.com → Developers → API Keys

### 3. Supabase 테이블 생성

Supabase Dashboard → SQL Editor에서 실행:

```sql
-- 사용자 테이블
CREATE TABLE users (
  id TEXT PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  plan TEXT DEFAULT 'free' CHECK (plan IN ('free', 'pro', 'business')),
  usage_count INTEGER DEFAULT 0,
  usage_reset_at TIMESTAMPTZ DEFAULT NOW(),
  stripe_customer_id TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 생성 이력 테이블 (analytics)
CREATE TABLE generation_logs (
  id BIGSERIAL PRIMARY KEY,
  user_id TEXT NOT NULL,
  product_name TEXT,
  platform TEXT,
  success BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

-- RLS 비활성화 (서버사이드 전용)
ALTER TABLE users DISABLE ROW LEVEL SECURITY;
ALTER TABLE generation_logs DISABLE ROW LEVEL SECURITY;
```

### 4. 실행

```bash
# Docker Compose로 실행
docker compose up -d

# 로그 확인
docker compose logs -f posting-ai-backend
```

접속:
- 랜딩 페이지: http://localhost:5021
- 앱 페이지: http://localhost:5021/app.html
- API 문서: http://localhost:5020/docs

---

## NAS Docker 배포 방법

```bash
# NAS SSH 접속
ssh nas-user@192.168.50.35

# 프로젝트 복사
scp -r ./posting-ai nas-user@192.168.50.35:/volume1/docker/posting-ai

# NAS에서 실행
cd /volume1/docker/posting-ai
docker compose up -d
```

Cloudflare 터널 설정 (선택):
```bash
# Cloudflare 터널에 subdomain 추가
# posting-ai.taekm33.org → localhost:5021 (frontend)
# posting-ai-api.taekm33.org → localhost:5020 (backend)
```

---

## API 문서

### POST /generate
포스팅 생성 (핵심 엔드포인트)

```json
// Request
{
  "product_name": "수제 가죽 지갑",
  "description": "이탈리아산 풀그레인 소가죽...",
  "tone": "친근함",
  "platform": null,
  "user_id": "user_abc123"
}

// Response
{
  "success": true,
  "data": {
    "instagram": "✨ 진짜 가죽의 품격...",
    "smartstore": "★ 핵심 포인트...",
    "blog": "## 수제 가죽 지갑 솔직 후기..."
  },
  "usage": {
    "used": 3,
    "limit": 5,
    "remaining": 2,
    "plan": "free"
  }
}
```

### GET /user/usage
사용량 조회

```
GET /user/usage?user_id=user_abc123
```

### POST /stripe/checkout
결제 링크 생성

```json
{
  "user_id": "user_abc123",
  "user_email": "user@example.com",
  "plan": "pro"
}
```

---

## 기술 스택

- **Backend**: FastAPI + Python 3.11
- **AI**: Anthropic Claude Sonnet 4.6 (프롬프트 캐싱)
- **Database**: Supabase (PostgreSQL)
- **Payment**: Stripe
- **Frontend**: Vanilla HTML + Tailwind CSS
- **Infra**: Docker Compose → NAS 배포

## 개발자 노트

- Claude API 프롬프트 캐싱: `system` 프롬프트에 `cache_control: {"type": "ephemeral"}` 적용으로 API 비용 최적화
- 사용량 제한: Supabase users 테이블의 `usage_count`로 관리, 매월 초기화 필요 (cron 설정 권장)
- Stripe 웹훅: 결제 완료 시 자동으로 플랜 업데이트
