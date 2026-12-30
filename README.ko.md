# Sysruna / brefin

AI 에이전트, RSS, 웹훅, SMTP, Telegram, Web Push를 통합하는 단방향 알림·중복 제거 허브(`:8799`)입니다.

[English README](./README.md) · [`llms.txt`](./llms.txt) · [`llms-full.txt`](./llms-full.txt) · [서비스 매니페스트](./manifest/sysruna-service.json) · [쇼케이스](https://www.sysruna.com/oss/brefin?lang=ko)

## 핵심 기능
- SHA-256 기반 알림 집계 및 중복 제거 허브
- RFC-001 무유출(Zero-Leak) 승인·멘션 알림 라우팅
- SMTP, Telegram, Web Push 및 SafeDok 지연 바인딩 지원

## 빠른 시작
```bash
git clone https://github.com/Sysruna/brefin.git
```

## 생태계 호환성 및 라이선스
- **독립 실행 우선**: 다른 모듈 없이 단독으로 설치·실행·검증할 수 있습니다.
- **공통 계약**: Draft 2020-12 JSON Schema(`v0.2.2` 바이트 잠금) 및 RFC 9457 Problem Details 준수.
- **MSA 오케스트레이션**: [`Sysruna/ereon`](https://github.com/Sysruna/ereon) 뒤에 표준 HTTP/MCP 인터페이스로 연결됩니다.
- **라이선스 및 기여**: `Apache-2.0` (`git commit -s` DCO 1.1 서명 필수). 보안 제보: [`SECURITY.md`](./SECURITY.md) / `space@sysruna.com`.
