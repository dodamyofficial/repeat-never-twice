#!/usr/bin/env python3
"""Generate the synthetic dataset for Repeat Never Twice.

Outputs
-------
data/root_causes.json   28 root causes (12 recurring + 16 one-off) with triage keywords
data/tickets_ko.json    40 Korean support tickets (all synthetic)
data/archive_answers.json  the approved resolution for each root cause (used as the
                          "day-0" human-verified answer that is promoted into Meko)

Everything here is invented for the hackathon: no real customer, order or person is used.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

# ---------------------------------------------------------------------------
# Root causes.  RC-01..RC-12 recur (a second ticket with the same cause arrives
# later); RC-13..RC-28 appear once.
# ---------------------------------------------------------------------------
ROOT_CAUSES = [
    {
        "id": "RC-01", "name": "Parcel stalled in transit (no scan for 3+ business days)",
        "category": "shipping", "recurring": True, "resolution_code": "SHIP-STALL-RESHIP",
        "policy_refs": ["KB-SHIP-02"],
        "required_actions": ["check_tracking_no_movement", "open_carrier_inquiry",
                             "reship_within_24h", "send_new_tracking_number"],
        "check_terms": ["재발송", "새 송장", "추가 비용"],
        "keywords": ["배송", "송장", "집하", "움직임", "안 와", "안와", "미도착", "준비 중", "준비중"],
    },
    {
        "id": "RC-02", "name": "Refund short by 3,000 KRW (change-of-mind shipping deduction)",
        "category": "refund", "recurring": True, "resolution_code": "RET-SHIPPING-FEE-DEDUCT",
        "policy_refs": ["KB-RET-02"],
        "required_actions": ["explain_change_of_mind_return", "confirm_3000_krw_shipping_deduction",
                             "send_refund_breakdown"],
        "check_terms": ["3,000원", "단순 변심", "배송비"],
        "keywords": ["환불", "3,000", "3천원", "덜", "차감", "반품"],
    },
    {
        "id": "RC-03", "name": "Email change verification mail never arrives",
        "category": "account", "recurring": True, "resolution_code": "ACC-EMAIL-VERIFY-RESEND",
        "policy_refs": ["KB-ACC-01"],
        "required_actions": ["ask_to_check_spam", "resend_verification_link",
                             "explain_30_minute_validity", "offer_manual_verification_with_order_number"],
        "check_terms": ["30분", "스팸함", "다시 보내기", "주문번호"],
        "keywords": ["이메일", "인증 메일", "인증메일", "인증", "메일이 안", "안 와요"],
    },
    {
        "id": "RC-04", "name": "Paid for an out-of-stock item",
        "category": "payment", "recurring": True, "resolution_code": "PAY-OOS-REFUND-COUPON",
        "policy_refs": ["KB-PAY-02"],
        "required_actions": ["confirm_out_of_stock", "full_refund_within_24h",
                             "issue_MIDORI10_coupon_30_days"],
        "check_terms": ["24시간", "전액 환불", "MIDORI10", "30일"],
        "keywords": ["품절", "결제", "취소됐", "재고"],
    },
    {
        "id": "RC-05", "name": "Parcel damaged in transit",
        "category": "refund", "recurring": True, "resolution_code": "RET-DAMAGED-RESHIP",
        "policy_refs": ["KB-RET-03"],
        "required_actions": ["request_3_photos_box_packaging_product", "offer_reship_or_full_refund",
                             "reship_within_24h", "handle_carrier_claim"],
        "check_terms": ["사진", "재발송", "환불", "24시간"],
        "keywords": ["깨져", "깨진", "파손", "찌그러", "박스", "부서"],
    },
    {
        "id": "RC-06", "name": "First size exchange (free)",
        "category": "product", "recurring": True, "resolution_code": "PRD-SIZE-EXCHANGE-FREE",
        "policy_refs": ["KB-PRD-01"],
        "required_actions": ["confirm_first_exchange_free", "arrange_pickup", "send_new_size",
                             "note_second_exchange_3000"],
        "check_terms": ["무료", "수거", "7일", "3,000원"],
        "keywords": ["사이즈", "교환", "커요", "커서", "작아"],
    },
    {
        "id": "RC-07", "name": "Duplicate card charge",
        "category": "payment", "recurring": True, "resolution_code": "PAY-DUP-VOID-3TO5D",
        "policy_refs": ["KB-PAY-01"],
        "required_actions": ["verify_duplicate_charge", "void_duplicate_charge",
                             "explain_3_to_5_business_days"],
        "check_terms": ["중복 결제", "취소", "3~5영업일", "거래번호"],
        "keywords": ["두 번", "중복", "두번", "결제", "빠져", "찍혔"],
    },
    {
        "id": "RC-08", "name": "Coupon not applied (minimum amount / one per order)",
        "category": "payment", "recurring": True, "resolution_code": "PAY-COUPON-MINORDER-ONEONLY",
        "policy_refs": ["KB-PAY-03"],
        "required_actions": ["check_min_order_amount", "explain_one_coupon_per_order",
                             "explain_no_combine_membership"],
        "check_terms": ["최소 주문 금액", "한 장", "멤버십"],
        "keywords": ["쿠폰", "적용", "사용 불가", "할인"],
    },
    {
        "id": "RC-09", "name": "Tax invoice requested",
        "category": "payment", "recurring": True, "resolution_code": "PAY-TAXINVOICE-BY-10TH",
        "policy_refs": ["KB-PAY-04"],
        "required_actions": ["collect_business_info", "issue_by_10th_of_following_month"],
        "check_terms": ["세금계산서", "10일", "사업자등록번호", "대표자"],
        "keywords": ["세금계산서", "사업자", "법인", "발급", "발행"],
    },
    {
        "id": "RC-10", "name": "Address change after the tracking number was issued",
        "category": "shipping", "recurring": True, "resolution_code": "SHIP-ADDR-AFTER-TRACKING",
        "policy_refs": ["KB-SHIP-03"],
        "required_actions": ["check_order_status", "advise_customer_to_contact_carrier",
                             "explain_returned_reship_fee_3000"],
        "check_terms": ["송장", "CJ대한통운", "3,000원"],
        "keywords": ["주소", "동호수", "배송지", "변경", "바꾸"],
    },
    {
        "id": "RC-11", "name": "Review points not credited after 7 days",
        "category": "account", "recurring": True, "resolution_code": "MEM-REVIEW-POINTS-MANUAL",
        "policy_refs": ["KB-MEM-01"],
        "required_actions": ["confirm_purchase_confirmed", "check_7_days_elapsed",
                             "manually_credit_500_points"],
        "check_terms": ["500", "7일", "지급"],
        "keywords": ["포인트", "후기", "리뷰", "적립"],
    },
    {
        "id": "RC-12", "name": "Subscription cancellation deadline",
        "category": "subscription", "recurring": True, "resolution_code": "MEM-SUBSCRIPTION-CANCEL-DEADLINE",
        "policy_refs": ["KB-MEM-02"],
        "required_actions": ["check_next_billing_date", "cancel_until_3_days_before",
                             "explain_no_retroactive_cancellation"],
        "check_terms": ["3일 전", "결제일", "소급"],
        "keywords": ["정기", "구독", "해지", "케어", "결제일"],
    },
    # ---- one-off root causes ------------------------------------------------
    {
        "id": "RC-13", "name": "Password reset link expired",
        "category": "account", "recurring": False, "resolution_code": "ACC-PW-RESET-EXPIRED",
        "policy_refs": ["KB-ACC-02"],
        "required_actions": ["explain_30_minute_expiry", "request_new_link_from_sign_in"],
        "check_terms": ["30분", "새로", "비밀번호 찾기"],
        "keywords": ["비밀번호", "재설정", "링크", "만료"],
    },
    {
        "id": "RC-14", "name": "Account merge request",
        "category": "account", "recurring": False, "resolution_code": "ACC-NO-MERGE",
        "policy_refs": ["KB-ACC-03"],
        "required_actions": ["explain_merge_not_supported", "offer_guest_order_lookup"],
        "check_terms": ["합칠 수", "이메일", "주문번호"],
        "keywords": ["계정", "합칠", "합치", "통합", "이전 계정"],
    },
    {
        "id": "RC-15", "name": "Manufacturing defect (photo proof)",
        "category": "product", "recurring": False, "resolution_code": "PRD-DEFECT-PHOTO",
        "policy_refs": ["KB-PRD-02"],
        "required_actions": ["request_defect_photo", "offer_exchange_or_full_refund", "free_shipping"],
        "check_terms": ["사진", "교환", "환불"],
        "keywords": ["봉제", "불량", "풀려", "지퍼", "하자", "박음질"],
    },
    {
        "id": "RC-16", "name": "Second size exchange (3,000 KRW)",
        "category": "product", "recurring": False, "resolution_code": "PRD-SIZE-EXCHANGE-2ND-3000",
        "policy_refs": ["KB-PRD-01"],
        "required_actions": ["confirm_second_exchange_costs_3000", "check_within_7_days_unworn"],
        "check_terms": ["두 번째", "3,000원"],
        "keywords": ["또 교환", "두 번째", "또 사이즈", "한 번 교환", "한 번 사이즈"],
    },
    {
        "id": "RC-17", "name": "Cancel order before shipped",
        "category": "shipping", "recurring": False, "resolution_code": "SHIP-CANCEL-BEFORE-SHIP",
        "policy_refs": ["KB-SHIP-03"],
        "required_actions": ["confirm_status_preparing", "cancel_free_from_order_page"],
        "check_terms": ["취소", "무료"],
        "keywords": ["주문 취소", "취소하고", "아직 배송 준비"],
    },
    {
        "id": "RC-18", "name": "Order history missing (paid with another email)",
        "category": "account", "recurring": False, "resolution_code": "ACC-GUEST-ORDER-LOOKUP",
        "policy_refs": ["KB-ACC-03"],
        "required_actions": ["explain_order_tied_to_checkout_email", "lookup_as_guest_with_order_number_phone"],
        "check_terms": ["이메일", "주문번호", "휴대폰"],
        "keywords": ["주문 내역", "안 보여", "내역이", "로그인했는데"],
    },
    {
        "id": "RC-19", "name": "Points usage and expiry",
        "category": "account", "recurring": False, "resolution_code": "MEM-POINTS-USE-EXPIRY",
        "policy_refs": ["KB-MEM-04"],
        "required_actions": ["explain_1_point_1_krw", "explain_1_year_expiry"],
        "check_terms": ["1년", "1원"],
        "keywords": ["포인트", "쓰는", "사용", "소멸", "언제"],
    },
    {
        "id": "RC-20", "name": "Remote-area shipping surcharge",
        "category": "shipping", "recurring": False, "resolution_code": "SHIP-REMOTE-EXTRA-FEE",
        "policy_refs": ["KB-SHIP-01"],
        "required_actions": ["explain_remote_area_3000_surcharge", "extra_2_business_days"],
        "check_terms": ["도서산간", "3,000원", "2영업일"],
        "keywords": ["제주", "도서산간", "배송비", "추가"],
    },
    {
        "id": "RC-21", "name": "Gift wrap after payment",
        "category": "product", "recurring": False, "resolution_code": "PRD-GIFTWRAP-AFTER-PAY",
        "policy_refs": ["KB-PRD-04"],
        "required_actions": ["explain_gift_wrap_checkout_only", "suggest_cancel_and_reorder_before_shipped"],
        "check_terms": ["2,000원", "결제", "취소"],
        "keywords": ["선물 포장", "선물포장", "포장"],
    },
    {
        "id": "RC-22", "name": "Size chart question",
        "category": "product", "recurring": False, "resolution_code": "PRD-SIZE-CHART-REFER",
        "policy_refs": ["KB-PRD-03"],
        "required_actions": ["refer_to_product_page_size_chart", "note_1cm_tolerance"],
        "check_terms": ["사이즈 표", "1cm"],
        "keywords": ["사이즈표", "치수", "사이즈 표", "몇 cm", "실측"],
    },
    {
        "id": "RC-23", "name": "Coupon + membership discount stacking",
        "category": "payment", "recurring": False, "resolution_code": "PAY-COUPON-NO-STACK",
        "policy_refs": ["KB-PAY-03"],
        "required_actions": ["explain_coupon_cannot_combine_with_membership"],
        "check_terms": ["멤버십", "함께"],
        "keywords": ["멤버십", "쿠폰", "같이", "함께", "중복"],
    },
    {
        "id": "RC-24", "name": "Receipt PDF download",
        "category": "payment", "recurring": False, "resolution_code": "PAY-RECEIPT-DOWNLOAD",
        "policy_refs": ["KB-PAY-04"],
        "required_actions": ["guide_to_order_history_receipt_pdf", "mention_tax_invoice_is_separate"],
        "check_terms": ["주문 내역", "PDF"],
        "keywords": ["영수증", "pdf", "증빙"],
    },
    {
        "id": "RC-25", "name": "Recipient phone number change in transit",
        "category": "shipping", "recurring": False, "resolution_code": "SHIP-PHONE-UPDATE",
        "policy_refs": ["KB-SHIP-03"],
        "required_actions": ["advise_customer_to_contact_carrier_with_tracking_number"],
        "check_terms": ["운송장", "CJ대한통운"],
        "keywords": ["전화번호", "수령인", "번호가 바뀌", "연락처"],
    },
    {
        "id": "RC-26", "name": "Return shipping fee for defective item",
        "category": "refund", "recurring": False, "resolution_code": "RET-DEFECT-FREE-SHIPPING",
        "policy_refs": ["KB-RET-02"],
        "required_actions": ["confirm_defective_return_ships_free", "full_refund_including_shipping"],
        "check_terms": ["전액", "배송비"],
        "keywords": ["불량", "반품", "택배비", "누가"],
    },
    {
        "id": "RC-27", "name": "Welcome coupon after re-registration",
        "category": "account", "recurring": False, "resolution_code": "ACC-REJOIN-COUPON-ONCE",
        "policy_refs": ["KB-ACC-04"],
        "required_actions": ["explain_welcome_coupon_once_per_person"],
        "check_terms": ["한 번", "휴대폰"],
        "keywords": ["탈퇴", "재가입", "다시 가입", "신규 쿠폰"],
    },
    {
        "id": "RC-28", "name": "Subscription delivery date change",
        "category": "subscription", "recurring": False, "resolution_code": "MEM-SUB-DATE-CHANGE",
        "policy_refs": ["KB-MEM-03"],
        "required_actions": ["change_in_my_page_until_3_days_before_billing"],
        "check_terms": ["3일 전", "마이페이지"],
        "keywords": ["정기구독", "배송일", "미루", "변경", "주소"],
    },
]

# ---------------------------------------------------------------------------
# Gold answers for the 12 recurring root causes ("day-0 approved answer").
# ---------------------------------------------------------------------------
APPROVED_ANSWERS = {
    "RC-01": "안녕하세요, 미도리 스튜디오입니다. 주문번호 {order} 건을 확인했습니다. 송장이 등록된 뒤 3영업일 이상 배송 이동이 없어 택배사에 조사를 요청했고, 오늘 바로 같은 상품으로 재발송해 드렸습니다. 새 송장번호는 [새 송장번호]이며 추가 비용은 없습니다. 보통 2~4영업일 안에 받아보실 수 있습니다. 불편을 드려 죄송합니다.",
    "RC-02": "안녕하세요, 미도리 스튜디오입니다. 단순 변심으로 인한 반품은 처음 배송에 사용된 배송비 3,000원을 환불 금액에서 차감합니다. 주문번호 {order} 건은 상품가 {amount}원에서 배송비 3,000원을 차감한 금액으로 환불 처리되었습니다. 상품 불량이나 오배송이었다면 배송비를 포함해 전액 환불해 드립니다. 이용해 주셔서 감사합니다.",
    "RC-03": "안녕하세요, 미도리 스튜디오입니다. 인증 메일은 발송 후 30분 동안만 유효합니다. 먼저 스팸함을 확인해 주시고, [인증 메일 다시 보내기] 버튼으로 새 링크를 받아 주세요. 그래도 10분 안에 오지 않으면 주문번호를 알려 주시면 수동으로 이메일 변경을 처리해 드리겠습니다.",
    "RC-04": "안녕하세요, 미도리 스튜디오입니다. 품절로 결제가 완료된 주문번호 {order} 건은 24시간 이내 전액 환불해 드립니다. 추가로 10% 할인 쿠폰 MIDORI10을 보내 드리며, 30일 동안 사용하실 수 있습니다. 기다리시게 해 죄송합니다.",
    "RC-05": "안녕하세요, 미도리 스튜디오입니다. 배송 중 파손으로 불편을 드려 죄송합니다. 처리를 위해 세 가지 사진을 보내 주세요: ① 겉 박스, ② 안쪽 포장재, ③ 파손된 상품. 사진 확인 후 재발송 또는 전액 환불 중 원하시는 방법으로 도와드리며, 재발송은 24시간 이내에 보내 드립니다. 택배사 보상 처리는 저희가 진행합니다.",
    "RC-06": "안녕하세요, 미도리 스튜디오입니다. 주문번호 {order}의 첫 번째 사이즈 교환은 무료입니다. 수거 신청을 도와드리고 원하시는 {size} 사이즈로 보내 드리겠습니다. 상품은 미착용 상태여야 하며, 배송받은 날부터 7일 안에 요청해 주셔야 합니다. 두 번째 교환부터는 3,000원이 발생합니다.",
    "RC-07": "안녕하세요, 미도리 스튜디오입니다. 확인 결과 주문번호 {order} 건이 중복 결제되어 중복 금액은 자동으로 취소 처리했습니다. 카드사 취소 반영에는 3~5영업일이 걸립니다. 5영업일이 지나도 입금되지 않으면 거래번호를 알려 주세요. 결제 담당팀에 바로 확인을 요청하겠습니다.",
    "RC-08": "안녕하세요, 미도리 스튜디오입니다. 쿠폰마다 최소 주문 금액이 정해져 있습니다. 주문 금액 {amount}원이 해당 쿠폰의 최소 금액에 미치지 않으면 적용되지 않습니다. 또한 쿠폰은 주문당 한 장만 사용할 수 있고, 멤버십 할인과는 함께 쓸 수 없습니다. 주문 금액을 확인해 주시면 적용 가능한 쿠폰을 안내해 드리겠습니다.",
    "RC-09": "안녕하세요, 미도리 스튜디오입니다. 세금계산서 발급을 도와드리겠습니다. 사업자등록번호, 상호(회사명), 대표자명, 받으실 이메일을 보내 주세요. 세금계산서는 다음 달 10일까지 발급됩니다. 주문번호 {order} 건은 확인되었습니다.",
    "RC-10": "안녕하세요, 미도리 스튜디오입니다. 주문번호 {order}은 이미 송장이 발급되어 '배송 중' 상태라 저희 쪽에서 주소를 바꿀 수 없습니다. 운송장 번호와 함께 CJ대한통운 고객센터로 직접 주소 변경을 요청해 주세요. 만약 반송 처리되면 재배송 비용 3,000원이 발생합니다.",
    "RC-11": "안녕하세요, 미도리 스튜디오입니다. 후기 포인트는 구매확정 후 7일 안에 지급됩니다. 주문번호 {order} 건은 7일이 지났음에도 포인트가 지급되지 않아, 후기를 확인한 뒤 500포인트를 수동으로 지급해 드리겠습니다. 불편을 드려 죄송합니다.",
    "RC-12": "안녕하세요, 미도리 스튜디오입니다. 미도리 케어 정기구독은 다음 결제일 3일 전까지 해지하시면 무료로 취소됩니다. 다음 결제일이 {billing}이면 그 3일 전까지 해지해 주세요. 결제일 이후 해지는 소급 적용되지 않으니 미리 신청해 주시기 바랍니다.",
}

# ---------------------------------------------------------------------------
# The 40 tickets.
#   seeds     T-001..T-012  (first occurrence of RC-01..RC-12, 2026-11-02..06)
#   one-offs  T-013..T-028  (RC-13..RC-28, 2026-11-07..28)
#   repeats   T-029..T-040  (second occurrence of RC-01..RC-12, 2026-12-01..14)
# Fields: id, created_at, channel, customer, title, body, order, amount,
#         root_cause, is_repeat, first_seen, answer_vars
# ---------------------------------------------------------------------------
TICKETS = [
    # ---- seeds -------------------------------------------------------------
    dict(id="T-001", created_at="2026-11-02T09:14:00+09:00", channel="web_form", customer="김*연",
         title="주문한 지 열흘 됐는데 아직도 '배송 준비 중'이에요",
         body="11월 2일에 주문한 니트(주문번호 20261102-0147)가 아직도 배송 준비 중이라고 떠요. 송장은 있는데 5일째 움직임이 없어요. 언제 받을 수 있나요?",
         order="20261102-0147", amount="59000", root_cause="RC-01", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-002", created_at="2026-11-02T13:40:00+09:00", channel="kakao", customer="이*은",
         title="환불받았는데 3,000원이 덜 들어왔어요",
         body="주문번호 20261102-0210 립밤을 단순 변심으로 반품했는데, 결제한 금액에서 3,000원이 빠진 금액만 입금됐어요. 왜 그런가요?",
         order="20261102-0210", amount="24000", root_cause="RC-02", is_repeat=False, first_seen=None,
         answer_vars={"refund": "21000"}),
    dict(id="T-003", created_at="2026-11-03T10:05:00+09:00", channel="email", customer="박*우",
         title="이메일 변경했는데 인증 메일이 안 와요",
         body="마이페이지에서 이메일을 새 주소로 바꿨는데 인증 메일이 안 옵니다. 스팸함에도 없어요. 주문은 계속 봐야 하는데 방법이 있을까요?",
         order="20261101-0088", amount="38000", root_cause="RC-03", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-004", created_at="2026-11-03T15:22:00+09:00", channel="web_form", customer="최*아",
         title="품절 상품이 결제됐어요",
         body="결제까지 마쳤는데 다음 날 보니 품절이라고 문자가 왔어요. 주문번호 20261103-0305입니다. 돈은 언제 돌려받나요?",
         order="20261103-0305", amount="42000", root_cause="RC-04", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-005", created_at="2026-11-04T08:50:00+09:00", channel="kakao", customer="정*민",
         title="배송된 그릇이 깨져서 왔어요",
         body="오늘 받은 머그컵 두 개 중 하나가 깨져서 왔습니다. 박스가 찌그러져 있었어요. 사진을 찍어 두긴 했는데 어떻게 해야 하나요?",
         order="20261101-0076", amount="32000", root_cause="RC-05", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-006", created_at="2026-11-04T11:30:00+09:00", channel="web_form", customer="강*희",
         title="사이즈가 커서 교환하고 싶어요",
         body="어제 받은 코트가 너무 커요. S로 교환하고 싶은데 비용이 드나요? 주문번호 20261104-0411입니다.",
         order="20261104-0411", amount="129000", root_cause="RC-06", is_repeat=False, first_seen=None,
         answer_vars={"size": "S"}),
    dict(id="T-007", created_at="2026-11-04T16:10:00+09:00", channel="email", customer="조*현",
         title="같은 주문이 두 번 결제됐어요",
         body="카드 명세서를 보니 같은 날 같은 금액이 두 번 찍혔어요. 주문번호 20261104-0455입니다. 한 번만 주문했어요.",
         order="20261104-0455", amount="68000", root_cause="RC-07", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-008", created_at="2026-11-05T09:25:00+09:00", channel="web_form", customer="윤*서",
         title="쿠폰이 적용이 안 돼요",
         body="회원가입 쿠폰이 있다고 해서 썼는데 결제창에서 계속 '사용 불가'라고 떠요. 주문 금액은 18,000원입니다.",
         order="20261105-0488", amount="18000", root_cause="RC-08", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-009", created_at="2026-11-05T13:05:00+09:00", channel="email", customer="임*수",
         title="세금계산서 발급 요청드립니다",
         body="법인 구매분 세금계산서를 받고 싶습니다. 주문번호 20261105-0502, 사업자번호는 123-45-67890입니다.",
         order="20261105-0502", amount="210000", root_cause="RC-09", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-010", created_at="2026-11-05T18:40:00+09:00", channel="kakao", customer="한*진",
         title="배송지 주소를 바꾸고 싶어요",
         body="어제 주문했는데 오늘 송장이 떴어요. 아파트 동호수를 잘못 적었는데 바꿀 수 있을까요? 주문번호 20261105-0531입니다.",
         order="20261105-0531", amount="45000", root_cause="RC-10", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-011", created_at="2026-11-06T09:55:00+09:00", channel="web_form", customer="오*빈",
         title="후기 쓰라고 해서 썼는데 포인트가 없어요",
         body="지난주에 구매확정하고 후기도 남겼는데 포인트 500점이 안 들어와요. 주문번호 20261101-0122입니다.",
         order="20261101-0122", amount="27000", root_cause="RC-11", is_repeat=False, first_seen=None,
         answer_vars={}),
    dict(id="T-012", created_at="2026-11-06T14:20:00+09:00", channel="email", customer="서*연",
         title="정기배송 해지하고 싶어요",
         body="미도리 케어 정기구독을 다음 달부터 그만하고 싶어요. 다음 결제일이 11월 20일이면 언제까지 해지해야 하나요?",
         order="SUB-2026-1012", amount="39000", root_cause="RC-12", is_repeat=False, first_seen=None,
         answer_vars={"billing": "11월 20일", "deadline": "11월 17일"}),
    # ---- one-offs ----------------------------------------------------------
    dict(id="T-013", created_at="2026-11-07T10:15:00+09:00", channel="web_form", customer="남*기",
         title="비밀번호 재설정 링크가 만료됐대요",
         body="어제 비밀번호 재설정 링크를 받았는데 오늘 누르니 만료됐다고 해요. 어떻게 하죠?",
         order="", amount="", root_cause="RC-13", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-014", created_at="2026-11-08T11:05:00+09:00", channel="email", customer="권*라",
         title="이전 계정과 지금 계정을 합칠 수 있나요?",
         body="예전에 다른 이메일로 가입한 계정이 있고 지금 계정도 있어요. 두 계정을 합칠 수 있나요? 예전 주문 내역이 보고 싶습니다.",
         order="", amount="", root_cause="RC-14", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-015", created_at="2026-11-09T09:35:00+09:00", channel="kakao", customer="신*하",
         title="니트 소매 봉제가 풀려서 왔어요",
         body="받은 니트 소매 끝 봉제가 풀려 있어요. 불량인 것 같은데 어떻게 해야 하나요?",
         order="20261106-0602", amount="54000", root_cause="RC-15", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-016", created_at="2026-11-10T14:00:00+09:00", channel="web_form", customer="류*정",
         title="한 번 교환했는데 또 사이즈를 바꾸고 싶어요",
         body="지난주에 한 번 사이즈 교환을 받았는데, 다시 한 사이즈 큰 걸로 바꾸고 싶어요. 또 무료로 되나요?",
         order="20261102-0188", amount="89000", root_cause="RC-16", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-017", created_at="2026-11-11T08:45:00+09:00", channel="web_form", customer="배*윤",
         title="주문 취소하려는데 아직 배송 준비 중이라고 떠요",
         body="방금 잘못 주문해서 취소하려고 하는데 상태가 '배송 준비 중'이에요. 취소하면 수수료가 있나요?",
         order="20261111-0715", amount="36000", root_cause="RC-17", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-018", created_at="2026-11-12T13:25:00+09:00", channel="kakao", customer="황*석",
         title="로그인했는데 주문 내역이 하나도 안 보여요",
         body="어제 산 상품이 주문 내역에 없어요. 이메일로 주문 확인 문자는 받았습니다.",
         order="20261111-0744", amount="29000", root_cause="RC-18", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-019", created_at="2026-11-14T10:30:00+09:00", channel="web_form", customer="안*영",
         title="포인트는 어떻게 쓰고 언제 사라지나요?",
         body="쌓인 포인트를 쓰려고 하는데 유효기간이 있는지 궁금합니다. 1포인트가 얼마인가요?",
         order="", amount="", root_cause="RC-19", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-020", created_at="2026-11-15T16:05:00+09:00", channel="web_form", customer="고*민",
         title="제주도인데 배송비 3,000원이 더 붙었어요",
         body="제주도로 주문했는데 결제창에서 배송비가 3,000원 더 붙었어요. 왜 추가되는 건가요?",
         order="20261115-0803", amount="31000", root_cause="RC-20", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-021", created_at="2026-11-17T09:10:00+09:00", channel="kakao", customer="문*아",
         title="결제 후에 선물 포장 추가할 수 있나요?",
         body="주문은 이미 결제했는데 선물 포장을 추가하고 싶어요. 가능할까요?",
         order="20261116-0830", amount="47000", root_cause="RC-21", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-022", created_at="2026-11-18T12:20:00+09:00", channel="web_form", customer="송*은",
         title="M이랑 L 치수가 어떻게 되나요?",
         body="가디건 M과 L 사이즈가 몇 cm인지 궁금해요. 키 163에 52kg인데 뭘 입어야 할까요?",
         order="", amount="", root_cause="RC-22", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-023", created_at="2026-11-20T15:50:00+09:00", channel="email", customer="장*욱",
         title="멤버십 할인 받고 있는데 쿠폰도 같이 쓸 수 있나요?",
         body="멤버십 할인을 받고 있는 계정이에요. 이번에 생긴 10% 쿠폰을 멤버십 할인과 같이 적용할 수 있나요?",
         order="", amount="", root_cause="RC-23", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-024", created_at="2026-11-21T11:15:00+09:00", channel="web_form", customer="이*경",
         title="결제 영수증을 PDF로 받고 싶어요",
         body="회사 경비 처리 때문에 결제 영수증이 필요한데 PDF로 다운로드할 수 있나요?",
         order="20261119-0891", amount="55000", root_cause="RC-24", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-025", created_at="2026-11-23T09:40:00+09:00", channel="kakao", customer="전*수",
         title="배송 중인데 수령인 전화번호가 바뀌었어요",
         body="주문한 상품이 배송 중인데 받는 사람 전화번호가 바뀌었어요. 어디에 말해야 하나요?",
         order="20261121-0925", amount="43000", root_cause="RC-25", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-026", created_at="2026-11-24T13:30:00+09:00", channel="web_form", customer="민*지",
         title="불량 상품인데 반품 택배비를 내야 하나요?",
         body="받은 상품에 하자가 있어서 반품하려고 해요. 이럴 때 반품 택배비는 제가 내는 건가요?",
         order="20261122-0951", amount="33000", root_cause="RC-26", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-027", created_at="2026-11-25T17:00:00+09:00", channel="web_form", customer="차*빈",
         title="탈퇴했다가 다시 가입하면 신규 쿠폰 또 받나요?",
         body="예전에 가입했다가 탈퇴했는데, 다시 가입하면 신규 가입 쿠폰을 또 받을 수 있나요?",
         order="", amount="", root_cause="RC-27", is_repeat=False, first_seen=None, answer_vars={}),
    dict(id="T-028", created_at="2026-11-28T10:25:00+09:00", channel="email", customer="유*하",
         title="정기구독 배송일을 다음 주로 미룰 수 있나요?",
         body="미도리 케어 다음 배송을 다음 주로 미루고 싶어요. 언제까지 변경해야 할까요?",
         order="SUB-2026-1012", amount="39000", root_cause="RC-28", is_repeat=False, first_seen=None, answer_vars={}),
    # ---- repeats (second occurrence of RC-01..RC-12) -----------------------
    dict(id="T-029", created_at="2026-12-01T09:05:00+09:00", channel="web_form", customer="홍*기",
         title="택배가 5일째 '집하' 상태예요",
         body="12월 1일에 산 가방(주문번호 20261201-0932)인데요, 송장번호는 나왔는데 5일째 집하에서 안 넘어가요. 그냥 기다리면 되나요?",
         order="20261201-0932", amount="78000", root_cause="RC-01", is_repeat=True, first_seen="T-001",
         answer_vars={}),
    dict(id="T-030", created_at="2026-12-02T11:20:00+09:00", channel="kakao", customer="노*아",
         title="반품 환불금에서 3천원이 빠졌어요",
         body="주문번호 20261202-0955, 향초를 단순 변심으로 반품했는데 환불금이 3,000원 적게 들어왔어요. 왜죠?",
         order="20261202-0955", amount="32000", root_cause="RC-02", is_repeat=True, first_seen="T-002",
         answer_vars={"refund": "29000"}),
    dict(id="T-031", created_at="2026-12-03T10:15:00+09:00", channel="email", customer="서*민",
         title="새 이메일로 인증 메일이 안 와요",
         body="이메일 주소를 바꿨는데 새 주소로 인증 메일이 안 옵니다. 스팸함도 확인했는데 없어요.",
         order="20261128-1010", amount="41000", root_cause="RC-03", is_repeat=True, first_seen="T-003",
         answer_vars={}),
    dict(id="T-032", created_at="2026-12-04T13:35:00+09:00", channel="web_form", customer="하*진",
         title="주문했는데 품절이라 문자가 왔어요",
         body="어제 결제한 주문(20261203-0981)이 오늘 품절이라고 문자가 왔어요. 환불은 언제 되나요?",
         order="20261203-0981", amount="39000", root_cause="RC-04", is_repeat=True, first_seen="T-004",
         answer_vars={}),
    dict(id="T-033", created_at="2026-12-05T09:40:00+09:00", channel="kakao", customer="표*서",
         title="택배 받았는데 안에 있던 제품이 깨져 있었어요",
         body="오늘 받은 접시가 깨져 있었어요. 박스도 찌그러져 있었고요. 사진은 찍어 뒀습니다. 어떻게 처리되나요?",
         order="20261202-0977", amount="28000", root_cause="RC-05", is_repeat=True, first_seen="T-005",
         answer_vars={}),
    dict(id="T-034", created_at="2026-12-07T14:50:00+09:00", channel="web_form", customer="진*우",
         title="코트 사이즈 교환 비용 문의",
         body="받은 코트가 커서 S로 교환하고 싶습니다. 주문번호 20261206-1022인데 교환 비용이 있나요?",
         order="20261206-1022", amount="139000", root_cause="RC-06", is_repeat=True, first_seen="T-006",
         answer_vars={"size": "S"}),
    dict(id="T-035", created_at="2026-12-08T10:05:00+09:00", channel="email", customer="백*호",
         title="결제가 두 번 빠져나갔어요",
         body="카드 앱을 보니 같은 금액이 두 번 결제됐어요. 주문번호 20261207-1033입니다. 한 번만 주문했어요.",
         order="20261207-1033", amount="54000", root_cause="RC-07", is_repeat=True, first_seen="T-007",
         answer_vars={}),
    dict(id="T-036", created_at="2026-12-09T15:10:00+09:00", channel="web_form", customer="설*아",
         title="쿠폰 사용이 안 됩니다",
         body="가입 쿠폰이 있는데 결제할 때 계속 사용 불가로 뜹니다. 주문 금액은 21,000원이에요.",
         order="20261209-1070", amount="21000", root_cause="RC-08", is_repeat=True, first_seen="T-008",
         answer_vars={}),
    dict(id="T-037", created_at="2026-12-10T09:25:00+09:00", channel="email", customer="남*헌",
         title="세금계산서 발행 문의",
         body="법인카드로 결제한 건 세금계산서를 받고 싶습니다. 주문번호 20261208-1044입니다.",
         order="20261208-1044", amount="180000", root_cause="RC-09", is_repeat=True, first_seen="T-009",
         answer_vars={}),
    dict(id="T-038", created_at="2026-12-11T11:40:00+09:00", channel="kakao", customer="구*연",
         title="주소 변경 가능할까요?",
         body="어제 주문했는데 송장이 이미 떴다고 해서요. 동호수를 잘못 적었는데 주소를 바꿀 수 있을까요? 주문번호 20261211-1091입니다.",
         order="20261211-1091", amount="49000", root_cause="RC-10", is_repeat=True, first_seen="T-010",
         answer_vars={}),
    dict(id="T-039", created_at="2026-12-12T16:15:00+09:00", channel="web_form", customer="탁*은",
         title="후기 포인트가 아직 안 들어왔어요",
         body="구매확정하고 후기까지 썼는데 500포인트가 아직 안 들어와요. 주문번호 20261201-0915입니다.",
         order="20261201-0915", amount="36000", root_cause="RC-11", is_repeat=True, first_seen="T-011",
         answer_vars={}),
    dict(id="T-040", created_at="2026-12-14T13:05:00+09:00", channel="email", customer="명*진",
         title="정기구독 해지 시점 문의",
         body="미도리 케어를 그만두려고요. 다음 결제일이 12월 20일인데 언제까지 해지해야 하나요?",
         order="SUB-2026-1012", amount="39000", root_cause="RC-12", is_repeat=True, first_seen="T-012",
         answer_vars={"billing": "12월 20일", "deadline": "12월 17일"}),
]


def _fmt_amount(amount: str) -> str:
    """59000 -> 59,000 (the human formatting used inside answers)."""
    try:
        return f"{int(amount):,}"
    except (TypeError, ValueError):
        return amount


def main() -> None:
    rc_by_id = {rc["id"]: rc for rc in ROOT_CAUSES}
    for rc in ROOT_CAUSES:
        if rc["id"] in APPROVED_ANSWERS:
            rc["approved_answer_template"] = APPROVED_ANSWERS[rc["id"]]
    out_tickets = []
    for t in TICKETS:
        rc = rc_by_id[t["root_cause"]]
        gold = {
            "resolution_code": rc["resolution_code"],
            "required_actions": rc["required_actions"],
            "check_terms": rc["check_terms"],
            "policy_refs": rc["policy_refs"],
        }
        if t["root_cause"] in APPROVED_ANSWERS:
            fmt = {"order": t["order"], "amount": _fmt_amount(t["amount"]),
                   "size": t["answer_vars"].get("size", ""),
                   "billing": t["answer_vars"].get("billing", ""),
                   "deadline": t["answer_vars"].get("deadline", "")}
            gold["answer_ko"] = APPROVED_ANSWERS[t["root_cause"]].format(**fmt)
        out_tickets.append({
            "id": t["id"], "created_at": t["created_at"], "channel": t["channel"],
            "customer": t["customer"], "title": t["title"], "body": t["body"],
            "order": t["order"], "amount": t["amount"],
            "category": rc["category"], "root_cause": t["root_cause"],
            "is_repeat": t["is_repeat"], "first_seen": t["first_seen"], "gold": gold,
        })

    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "root_causes.json").write_text(
        json.dumps({"root_causes": ROOT_CAUSES}, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA / "tickets_ko.json").write_text(
        json.dumps({"tickets": out_tickets}, ensure_ascii=False, indent=2), encoding="utf-8")

    print("tickets:", len(out_tickets), "| seeds:", sum(1 for t in out_tickets if not t["is_repeat"] and t["root_cause"] <= "RC-12"))
    print("repeats:", sum(1 for t in out_tickets if t["is_repeat"]),
          "| one-offs:", sum(1 for t in out_tickets if t["root_cause"] > "RC-12"))


if __name__ == "__main__":
    main()
