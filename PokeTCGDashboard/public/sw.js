// Online-only PWA. Do not put authenticated documents, APIs or writes in Cache Storage.
self.addEventListener('install',event=>event.waitUntil(self.skipWaiting()));
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()));
const offlinePage='<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TCG Lab</title><body><h1>ネットワークに接続してください</h1><p>TCG Labはオンラインで利用できます。接続後に再読み込みしてください。</p></body></html>';
self.addEventListener('fetch',event=>{
  const url=new URL(event.request.url);
  if(url.origin!==self.location.origin||event.request.method!=='GET')return;
  event.respondWith((async()=>{
    try{return await fetch(event.request,{cache:'no-store'});}
    catch{
      if(event.request.mode==='navigate')return new Response(offlinePage,{status:503,headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}});
      if(url.pathname.startsWith('/api/'))return new Response(JSON.stringify({error:'ネットワークに接続してください'}),{status:503,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}});
      return new Response('Offline',{status:503,headers:{'Cache-Control':'no-store'}});
    }
  })());
});
