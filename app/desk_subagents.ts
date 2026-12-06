import {register} from './desk_bridge.ts';
export default function(pi) {
  register(pi, {spawn_subagents:'역할(role)과 구체적 요청(task)을 jobs로 묶어 임시 에이전트 1~4명에게 맡긴다. 각 에이전트는 전달한 텍스트로 독립적으로 작업한다. 필요한 자료를 task에 포함한다.'});
}
