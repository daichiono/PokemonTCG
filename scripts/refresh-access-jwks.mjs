// Refresh the public verification keys from the configured Access issuer.
// Usage: node scripts/refresh-access-jwks.mjs, then wrangler secret bulk the generated file.
import {readFileSync,writeFileSync} from 'node:fs';

const config=JSON.parse(readFileSync('.wrangler/production-access.local','utf8'));
const issuer=config.ACCESS_ISSUER;
if(!/^https:\/\/[a-z0-9-]+\.cloudflareaccess\.com$/.test(issuer??''))throw Error('Invalid configured Access issuer');
const response=await fetch(issuer+'/cdn-cgi/access/certs',{redirect:'error',signal:AbortSignal.timeout(10000)});
if(!response.ok)throw Error('Access public keys unavailable: '+response.status);
const body=await response.json();
if(!Array.isArray(body.keys))throw Error('Invalid JWKS response');
const keys=body.keys.filter(key=>key.kty==='RSA'&&key.alg==='RS256'&&key.use==='sig'&&typeof key.kid==='string'&&typeof key.n==='string'&&typeof key.e==='string');
if(!keys.length||new Set(keys.map(key=>key.kid)).size!==keys.length)throw Error('Invalid RSA keys');
const fetched_at=Date.now();
const expires_at=fetched_at+7*24*60*60*1000;
writeFileSync('.wrangler/production-jwks.local',JSON.stringify({ACCESS_PINNED_JWKS:JSON.stringify({issuer,fetched_at,expires_at,keys})}),{mode:0o600});
console.log('Fetched',keys.length,'public keys; fallback expires',new Date(expires_at).toISOString());
