import fs from 'node:fs/promises';
import path from 'node:path';
import {randomUUID} from 'node:crypto';

const filename = /^[\p{L}\p{N}](?:[\p{L}\p{M}\p{N}_ -]{0,47}[\p{L}\p{M}\p{N}_-])?\.(json|txt|md|py)$/iu;
const reserved = /^(con|aux|nul|prn|com\d|lpt\d)\./i;
const valid = name => typeof name === 'string' && filename.test(name) && !reserved.test(name);
const response = text => ({content:[{type:'text',text}],details:{}});

async function draft(args) {
  const root = process.cwd();
  const files = (await fs.readdir(root,{withFileTypes:true})).filter(file => file.isFile() && valid(file.name));
  if (args.op === 'list') return response(files.map(file=>file.name).join('\n') || '(비어 있음)');
  if (!valid(args.file)) throw Error('허용되지 않은 원고 이름');
  const target = path.join(root,args.file);
  const stat = await fs.lstat(target).catch(error => {
    if (error.code !== 'ENOENT') throw error;
    return null;
  });
  if (stat && (!stat.isFile() || stat.nlink !== 1 || stat.size > 500000)) throw Error('일반 원고만 사용 가능');
  if (args.op === 'read') return response(await fs.readFile(target,'utf8'));
  let text = args.text;
  if (typeof text !== 'string' || !['edit','write'].includes(args.op)) throw Error('원고 내용 필요');
  if (args.op === 'edit') {
    const before = await fs.readFile(target,'utf8');
    if (!args.old || before.split(args.old).length !== 2) throw Error('수정 대상이 유일하지 않음');
    text = before.replace(args.old,()=>text);
  }
  if (Buffer.byteLength(text)>500000 || (!stat && files.length>=64)) throw Error('작업 폴더 용량 제한');
  const temp = path.join(root,'.draft-'+randomUUID()+'.tmp');
  try {
    await fs.writeFile(temp,text,{encoding:'utf8',flag:'wx'});
    await fs.rename(temp,target);
  } finally {
    await fs.rm(temp,{force:true});
  }
  return response('저장됨: '+args.file);
}

export default function(pi) {
  let pending = Promise.resolve();
  pi.registerTool({
    name:'desk_file', label:'학습 원고',
    description:'대화 작업 폴더에 .json, .txt, .md 원고와 격리 작업대용 .py 제작 코드를 저장하고 읽거나 편집한다.',
    parameters:{type:'object',properties:{op:{type:'string',enum:['list','read','write','edit']},
      file:{type:'string'},text:{type:'string'},old:{type:'string'}},required:['op']},
    execute(_,args) {
      const current = pending.then(()=>draft(args));
      pending = current.catch(()=>{});
      return current;
    },
  });
}
