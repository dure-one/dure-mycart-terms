# dure-mycart-terms

[dure-mycart](https://github.com/dure-one/dure-mycart) 소상공인 쇼핑몰 서비스의 업종별 기본 법률 문서 템플릿 모음입니다.

각 업종 폴더에는 다음 문서가 포함되어 있습니다:

| 파일 | 내용 | 출처 |
| --- | --- | --- |
| `terms.md` | 이용약관 | 공정거래위원회 표준약관 |
| `privacy.md` | 개인정보 처리방침 | 개인정보 보호법 제30조 |
| `cookie.md` | 쿠키 정책 | 자체 템플릿 |
| `returns.md` | 교환·반품·취소 안내 | 전자상거래법 제17조 (일부 업종) |
| `default-settings.json` | 인스톨러 기본 설정 | dure-mycart 설정 스키마 |

## 업종 목록

| 폴더 | 업종 | 적용 표준약관 | returns.md |
| --- | --- | --- | --- |
| `delivery/` | 배달·퀵서비스 | 이륜차 배송 표준약관 + 전자상거래 표준약관 | - |
| `develop/` | 소프트웨어 개발 | 전자상거래 표준약관 | ✓ (디지털 콘텐츠·라이선스 특약 포함) |
| `food/` | 음식점·카페 | 전자상거래 표준약관 | ✓ (신선식품·식품위생법 특약 포함) |
| `freight/` | 화물운송 | 화물자동차 표준약관 + 전자상거래 표준약관 | - |
| `lodging/` | 숙박 | 전자상거래 표준약관 | ✓ (예약 취소·소비자분쟁해결기준 기반) |
| `moving/` | 이사 | 이사화물 표준약관 + 전자상거래 표준약관 | - |
| `publishing/` | 출판·인쇄 | 전자상거래 표준약관 | ✓ (전자책·디지털 콘텐츠 특약 포함) |
| `retails/` | 소매·쇼핑몰 | 전자상거래 표준약관 | ✓ (일반 상품 기본 양식) |
| `taxi/` | 택시·운전대행 | 전자상거래 표준약관 | - |

## 템플릿 변수

`privacy.md`와 `cookie.md`, `returns.md`의 사업자 정보는 `{{변수명}}` 형식으로 표시되어 있습니다. 인스톨러가 아래 변수를 실제 값으로 치환합니다.

| 변수 | 설명 |
| --- | --- |
| `{{MYCART_SELLER_BUSINESS_NAME}}` | 상호명 |
| `{{MYCART_SELLER_REPRESENTATIVE}}` | 대표자명 |
| `{{MYCART_SELLER_CUSTOMER_SERVICE}}` | 고객센터 전화번호 |
| `{{MYCART_SELLER_EMAIL}}` | 고객센터 이메일 |
| `{{MYCART_SELLER_BUSINESS_REG_NUMBER}}` | 사업자 등록번호 |
| `{{MYCART_SELLER_BUSINESS_ADDRESS}}` | 사업장 소재지 |
| `{{MYCART_SELLER_ECOMMERCE_LICENSE}}` | 통신판매업 신고번호 |

`[PG사명]`, `[택배사명]`, `[우편번호]` 등 인스톨러 변수가 없는 항목은 운영 전 직접 치환이 필요합니다.

## 사용 방법

1. 해당 업종 폴더의 문서를 복사합니다.
2. 인스톨러가 `default-settings.json`을 읽어 `{{MYCART_SELLER_*}}` 변수를 자동으로 치환합니다.
3. `[PG사명]` 등 나머지 `[대괄호]` 항목은 실제 정보로 직접 치환합니다.
4. 개발팀에 쿠키 목록(`cookie.md` 3번 표)의 실제 키 이름과 만료 시간을 확인하세요.
5. 위탁 처리 업체가 추가되면 `privacy.md` 제3조를 반드시 갱신하세요.

## 운영 원칙

모든 문서는 **소상공인 직접 운영** 기준으로 작성되었습니다. 개인정보 처리 위탁은 PG사(결제대행)와 본인인증 기관(PASS 등)에 한하며, 별도 협력사·배달대행·택배사 등에 대한 위탁 조항은 포함되어 있지 않습니다.

## 표준약관 출처

공정거래위원회 표준약관: https://www.ftc.go.kr/www/selectBbsNttView.do?pageUnit=10&pageIndex=7&searchCnd=all&key=202&bordCd=201&nttSn=11139
