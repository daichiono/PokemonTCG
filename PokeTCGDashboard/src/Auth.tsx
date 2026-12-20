import {useEffect,useState} from 'react';
import type {FormEvent} from 'react';

export type Session = {id:string;name:string;mode:'local'|'access'};
type InstallEvent = Event & {prompt:()=>Promise<void>;userChoice:Promise<{outcome:string}>};
let installPrompt:InstallEvent|null=null;
window.addEventListener('beforeinstallprompt',event=>{
  event.preventDefault();
  installPrompt=event as InstallEvent;
});
window.addEventListener('appinstalled',()=>{installPrompt=null;});

export function registerPwa() {
  if('serviceWorker' in navigator)void navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'}).catch(()=>{ /* Browser support may vary. */ });
}

export function Login(){
  const [member,setMember]=useState('member1'),[password,setPassword]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
  async function submit(event:FormEvent){
    event.preventDefault();
    if(busy)return;
    setBusy(true);setError('');
    try{
      const response=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({member,password}),cache:'no-store'});
      const result=await response.json();
      if(!response.ok)throw Error(result.error??'ログインできませんでした');
      setPassword('');
      window.location.replace('/');
    }catch(e){setError(e instanceof Error?e.message:'ログインできませんでした');}
    finally{setBusy(false);}
  }
  return <div className="auth-page"><section className="auth-card"><div className="auth-logo"><img src="/icon-192.png" alt="" width="52" height="52"/><strong>TCG Lab</strong></div><h1>ログイン</h1><p className="auth-intro">許可されたメンバーでアクセスしてください。</p><form onSubmit={submit}><label>メンバー<select value={member} onChange={e=>setMember(e.target.value)}><option value="member1">メンバー1</option><option value="member2">メンバー2</option></select></label><label>アクセスキー<input required type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)}/></label><button className="action" type="submit" disabled={busy||!password}>ログイン</button><p role="alert" className="auth-error">{error}</p></form><small className="auth-mode">ローカル認証</small></section></div>;
}

export function Offline(){
  return <div className="auth-page"><section className="auth-card"><div className="auth-logo"><img src="/icon-192.png" alt="" width="52" height="52"/><strong>TCG Lab</strong></div><h1>ネットワークに接続してください</h1><p>オンラインになったら再読み込みしてください。</p><button className="action" onClick={()=>location.reload()}>再読み込み</button></section></div>;
}

export function SessionControls({session}:{session:Session}){
  const [help,setHelp]=useState(false),[message,setMessage]=useState(''),[busy,setBusy]=useState(false);
  const standalone=window.matchMedia('(display-mode: standalone)').matches;
  async function install(){
    if(installPrompt){const prompt=installPrompt;installPrompt=null;await prompt.prompt();await prompt.userChoice;}
    else setHelp(v=>!v);
  }
  async function signOut(){
    setBusy(true);setMessage('');
    try{
      const response=await fetch('/api/auth/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',cache:'no-store'});
      if(response.status===401){location.replace(session.mode==='local'?'/login':'/');return;}
      if(!response.ok)throw Error('ログアウトできませんでした');
      const result=await response.json();
      location.replace(result.redirect);
    }catch(e){setMessage(e instanceof Error?e.message:'ログアウトできませんでした');setBusy(false);}
  }
  return <div className="session-controls"><span className="session-name">{session.name}</span>{!standalone&&<button type="button" className="session-button" onClick={()=>void install()}>アプリを追加</button>}<button className="session-button" disabled={busy} onClick={()=>void signOut()}>ログアウト</button>{help&&<div className="install-help"><b>ホーム画面に追加</b><p>PC：ブラウザのアドレスバーまたはメニューからアプリをインストールします。</p><p>iPhone：Safariの共有メニューから「ホーム画面に追加」を選択します。</p><p>Android：ブラウザのメニューから「ホーム画面に追加」または「インストール」を選択します。</p><button className="session-button" onClick={()=>setHelp(false)}>閉じる</button></div>}{message&&<span role="alert">{message}</span>}</div>;
}

// Recheck on focus, tab restore, and at intervals so an expired/revoked session is removed from the UI.
export function SessionMonitor({session,onOffline}:{session:Session;onOffline:()=>void}){
  useEffect(()=>{
    let active=true;
    async function check(){
      if(!navigator.onLine){if(active)onOffline();return;}
      try{
        const response=await fetch('/api/auth/session',{cache:'no-store'});
        if(!active)return;
        if(response.status===401){location.replace(session.mode==='local'?'/login':'/');return;}
        if(!response.ok)onOffline();
        else{
          const current=await response.json();
          if(active&&current.id!==session.id)location.reload();
        }
      }catch{if(active)onOffline();}
    }
    const visibility=()=>{if(document.visibilityState==='visible')void check();};
    const interval=window.setInterval(()=>void check(),60000);
    window.addEventListener('focus',check);window.addEventListener('pageshow',check);window.addEventListener('offline',onOffline);
    document.addEventListener('visibilitychange',visibility);
    return()=>{active=false;window.clearInterval(interval);window.removeEventListener('focus',check);window.removeEventListener('pageshow',check);window.removeEventListener('offline',onOffline);document.removeEventListener('visibilitychange',visibility);};
  },[session,onOffline]);
  return null;
}
