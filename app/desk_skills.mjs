export default function registerSkills(pi) {
  const {skills = [], announce = false} = JSON.parse(process.env.ROOST_SKILL_CONFIG || '{}');
  const available = () => {
    const active = new Set(pi.getActiveTools());
    return skills.filter(skill => skill.tools.every(name => active.has(name)));
  };
  pi.on('before_agent_start', event => {
    if (!announce || !pi.getActiveTools().includes('read_skill')) return;
    const catalog = available().map(skill => skill.id + ' (' + skill.label + ')');
    if (catalog.length) event.systemPromptOptions.promptGuidelines.push(
      '요청이 다음 절차에 해당할 때 read_skill로 해당 지침을 읽는다. 사용 가능한 스킬: ' + catalog.join(', ')
    );
  });
  pi.registerTool({
    name: 'read_skill', label: '작업 스킬', description: '현재 사용 가능한 절차 목록 또는 지정한 스킬의 지침을 읽는다.',
    parameters: {type: 'object', properties: {id: {type: 'string'}}},
    async execute(_, {id}) {
      const entries = available();
      const skill = entries.find(entry => entry.id === id);
      if (id && !skill) throw Error('현재 대화에서 사용할 수 없는 스킬입니다.');
      const text = skill ? skill.guide : entries.map(entry => entry.id + ' · ' + entry.label).join('\n') || '사용 가능한 스킬이 없습니다.';
      return {content: [{type: 'text', text}], details: {}};
    },
  });
}
