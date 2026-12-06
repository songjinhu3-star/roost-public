import {register} from './desk_bridge.ts';
export default function(pi){register(pi,{merge_csv:'이번 메시지의 CSV 두 개를 열 이름에 맞춰 합치고 완전히 같은 행만 제거한 XLSX를 생성한다. 이전 첨부 두 개는 workspace_assets로 확인 후 first_id와 second_id에 각각 첫째·둘째 첨부 번호를 넣는다. 월별 합계와 그래프 요청은 실제 CSV의 날짜 열 이름 date_column과 금액 열 이름 amount_column을 함께 지정한다. 검증 후 다운로드 링크는 앱이 붙인다.'})}
