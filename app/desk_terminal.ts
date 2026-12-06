import {register} from './desk_bridge.ts';
export default function(pi) { register(pi, {open_terminal:'사용자가 터미널 열기를 요청하면 우측 작업 패널에 터미널 탭을 연다. 탭 열기만 요청하며 명령 입력이나 실행은 하지 않는다.'}); }
