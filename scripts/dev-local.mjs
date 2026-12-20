import {spawn} from 'node:child_process';
import './setup-local-auth.mjs';

const child=spawn(process.execPath,[
  'node_modules/wrangler/bin/wrangler.js','dev','--local','--persist-to','.wrangler/d2-final','--port','8787','--env-file','.wrangler/auth/local-auth.env'
],{stdio:'inherit',env:{...process.env,X_LOCAL_EXPLORER:'false',X_LOCAL_OBSERVABILITY:'false',WRANGLER_SEND_METRICS:'false'}});
child.on('exit',code=>process.exit(code??0));
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>child.kill(signal));
