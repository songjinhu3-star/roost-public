import {register} from './desk_bridge.ts';
export default function(pi){register(pi,{thread_attachment:'사용자가 같은 대화에서 이전에 첨부한 파일을 언급하면 이 도구로 확인한다. 인자 없음: 최근 파일 번호와 이름 목록. number: 해당 파일 읽기. PDF는 page(기본 1)로 원본 페이지를 읽는다. 조회하지 않고 내용을 추측하지 않는다.'})}
