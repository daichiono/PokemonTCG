import {randomBytes,createHash} from 'node:crypto';
import {mkdirSync,writeFileSync,existsSync} from 'node:fs';
const directory='.wrangler/auth';
const credentials=directory+'/credentials.local';
const environment=directory+'/local-auth.env';
mkdirSync(directory,{recursive:true});
if(existsSync(credentials)||existsSync(environment)){
  if(!existsSync(credentials)||!existsSync(environment))throw Error('認証ファイルの片方がありません。バックアップを確認してください。');
  console.log('ローカル認証ファイルは設定済みです: '+credentials);
} else {
  const members=[1,2].map(n=>({id:'member'+n,key:randomBytes(24).toString('base64url')}));
  const digest=key=>createHash('sha256').update(key).digest('hex');
  writeFileSync(credentials,members.map(m=>m.id+': '+m.key).join('\n')+'\n',{flag:'wx',mode:0o600});
  try{writeFileSync(environment,'AUTH_MODE=local\nLOCAL_MEMBER1_HASH='+digest(members[0].key)+'\nLOCAL_MEMBER2_HASH='+digest(members[1].key)+'\n',{flag:'wx',mode:0o600});}
  catch{throw Error('認証ファイル作成が中断されました。credentials.localを保管し、設定ファイルを復元してください。');}
  console.log('2名分のローカルアクセスキーを生成しました: '+credentials);
}
