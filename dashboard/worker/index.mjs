// One fixed public wallet. HTTP and MCP share the same rate-limited, server-verified cache.
const WALLET='MriyaNN8TMp6qRWjfr723PK7xgQK7yCt7Kg2v2PQu7X'
const WSOL='So11111111111111111111111111111111111111112'
const RPC='https://solana-rpc.publicnode.com'
const validSig=s=>typeof s==='string' && /^[1-9A-HJ-NP-Za-km-z]{85,88}$/.test(s)
const now=()=>Math.floor(Date.now()/1000)
const TTL=7*86400, WINDOW=900
const dex={
 pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA:'pump',
 LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo:'dlmm',
 dPro1D5wiqnGMH8vMDG23jh35btTHoWdyqXjqkqxe8n:'pro',
 cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG:'damm',
 CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C:'cpmm',
 CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK:'clmm',
 whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc:'orca'
}
function decode(tx,ref){
 const m=tx?.meta, t=tx?.transaction
 if(!m||t?.signatures?.[0]!==ref.signature||tx.slot!==ref.slot||(m.err==null)!==!!ref.ok||!Number.isSafeInteger(m.fee))return null
 const keys=[...t.message.accountKeys,...(m.loadedAddresses?.writable||[]),...(m.loadedAddresses?.readonly||[])]
 const i=keys.indexOf(WALLET)
 if(i<0||!Number.isSafeInteger(m.preBalances[i])||!Number.isSafeInteger(m.postBalances[i]))return null
 const d=new Map()
 for(const [side,sign] of [['preTokenBalances',-1n],['postTokenBalances',1n]]){
  for(const b of m[side]||[])if(b.owner===WALLET)d.set(b.mint,(d.get(b.mint)||0n)+sign*BigInt(b.uiTokenAmount.amount))
 }
 const delta=Number(BigInt(m.postBalances[i])-BigInt(m.preBalances[i])+(d.get(WSOL)||0n))
 if(!Number.isSafeInteger(delta))return null
 const names=new Set()
 for(const ix of [...t.message.instructions,...(m.innerInstructions||[]).flatMap(x=>x.instructions)]){
  const k=keys[ix.programIdIndex]
  if(Object.hasOwn(dex,k))names.add(dex[k])
 }
 return {fee:m.fee,delta,other:+[...d].some(([k,v])=>k!==WSOL&&v!==0n),venues:[...names].join(',')}
}
const problem=(code,delay=0)=>Object.assign(new Error(code),{codeName:code,delay})
async function rpc(payload){
 const response=await fetch(RPC,{method:'POST',redirect:'error',headers:{'Content-Type':'application/json','Accept':'application/json'},body:JSON.stringify(payload),signal:AbortSignal.timeout(6500)})
 if(!response.ok)throw problem('http_'+response.status,Math.min(600,Number(response.headers.get('retry-after'))||0))
 const body=await response.json()
 if(body?.error)throw problem('rpc_'+Number(body.error.code))
 return body
}
async function page(opts){
 const {result}=await rpc({jsonrpc:'2.0',id:1,method:'getSignaturesForAddress',params:[WALLET,{commitment:'finalized',...opts}]})
 if(!Array.isArray(result)||result.length>opts.limit)throw problem('invalid_page')
 return result.map(x=>{
  if(!validSig(x.signature)||!Number.isSafeInteger(x.slot)||!Number.isInteger(x.blockTime)||x.err===undefined||x.confirmationStatus!=='finalized')throw problem('invalid_signature')
  return [x.signature,x.slot,Number.isInteger(x.transactionIndex)?x.transactionIndex:-1,x.blockTime,Number(x.err===null)]
 })
}
async function addEvents(db,items){
 const ops=[]
 for(let p=0;p<items.length;p+=300){
  ops.push(db.prepare(`INSERT OR IGNORE INTO mriya_events (signature,slot,idx,seconds,ok)
   SELECT json_extract(value,'$[0]'),json_extract(value,'$[1]'),json_extract(value,'$[2]'),json_extract(value,'$[3]'),json_extract(value,'$[4]') FROM json_each(?)`).bind(JSON.stringify(items.slice(p,p+300))))
 }
 if(ops.length)await db.batch(ops)
}
async function details(db,maximum){
 const pending=(await db.prepare('SELECT signature,slot,ok FROM mriya_events WHERE fee IS NULL AND retries < 4 ORDER BY seconds DESC,slot DESC,idx DESC LIMIT ?').bind(maximum).all()).results
 if(!pending.length)return null
 const req=pending.map((x,id)=>({id,jsonrpc:'2.0',method:'getTransaction',params:[x.signature,{encoding:'json',commitment:'finalized',maxSupportedTransactionVersion:1}]}))
 // PublicNode allows a single getTransaction per call. Bound concurrency and wall time.
 const data=[]
 let stopped=null
 for(let i=0;i<req.length;i+=2){
  const pair=await Promise.allSettled(req.slice(i,i+2).map(rpc))
  for(const message of pair){
   if(message.status==='fulfilled')data.push(message.value)
   else stopped=message.reason?.codeName||'detail_fetch_error'
  }
  if(stopped)break
 }
 const ops=[]
 let missing=false
 for(const [i,ref] of pending.entries()){
  const item=data.find(a=>a.id===i)
  if(!item)continue
  if(item?.error?.code===429){missing=true;continue}
  const val=decode(item?.result,ref)
  if(!val){missing=true;ops.push(db.prepare('UPDATE mriya_events SET retries=retries+1 WHERE signature=?').bind(ref.signature));continue}
  ops.push(db.prepare('UPDATE mriya_events SET fee=?,delta=?,other=?,venues=? WHERE signature=?').bind(val.fee,val.delta,val.other,val.venues,ref.signature))
 }
 if(ops.length)await db.batch(ops)
 return stopped||(missing?'partial_details':null)
}
async function sync(db){
 const t=now()
 let s=await db.prepare('SELECT * FROM mriya_sync WHERE id=1').first()
 if(s?.lease>t)return
 const locked=await db.prepare(`INSERT INTO mriya_sync (id,lease) VALUES (1,?) ON CONFLICT(id) DO UPDATE SET lease=excluded.lease WHERE mriya_sync.lease<=? RETURNING *`).bind(t+55,t).first()
 if(!locked)return
 s=locked
 try{
  // The head advances only after a durable insert. Overflow intervals are stitched independently.
  const limit=s.head && t-s.checked<60 ? 100 : 1000
  const items=await page(s.head?{until:s.head,limit}:{limit})
  await addEvents(db,s.head?items:items.filter((x,i)=>i<100||x[3]>=t-WINDOW))
  let gaps=JSON.parse(s.backlog||'[]'),detailError=null
  if(s.head&&items.length===limit)gaps.push([items.at(-1)[0],s.head,items.at(-1)[3]])
  gaps=gaps.filter(g=>g[2]>t-TTL)
  for(let pass=0;gaps.length&&pass<2;pass++){
   const [before,until]=gaps[0]
   const chunk=await page({before,until,limit:1000})
   await addEvents(db,chunk.filter(x=>x[3]>t-TTL))
   if(chunk.length===1000&&chunk.at(-1)[3]>t-TTL)gaps[0]=[chunk.at(-1)[0],until,chunk.at(-1)[3]]
   else gaps.shift()
  }
  // Persist signature progress before requesting slower transaction metadata.
  await db.prepare('UPDATE mriya_sync SET head=?,checked=?,first_seen=?,backlog=?,fails=0,last_error=NULL WHERE id=1 AND lease=?')
    .bind(items[0]?.[0]||s.head||null,now(),s.first_seen||t,JSON.stringify(gaps),t+55).run()
  try{detailError=await details(db,s.fails||s.detail_error?3:8)}catch(e){detailError=e.codeName||'detail_fetch_error'}
  await db.batch([
   db.prepare('DELETE FROM mriya_events WHERE signature IN (SELECT signature FROM mriya_events WHERE seconds < ? ORDER BY seconds LIMIT 2500)').bind(t-TTL),
   db.prepare('UPDATE mriya_sync SET lease=?,detail_error=? WHERE id=1 AND lease=?').bind(t+12,detailError,t+55)
  ])
 }catch(e){
  const wait=Math.max(e.delay||0,Math.min(180,12*2**Math.min(4,s.fails)))
  await db.prepare('UPDATE mriya_sync SET lease=?,fails=fails+1,last_error=? WHERE id=1 AND lease=?').bind(now()+wait,e.codeName||'network_error',t+55).run()
 }
}
const fields='signature,slot,idx,seconds,ok,fee,delta,other,venues'
async function snapshot(db,limit=100,refresh=true){
 if(refresh)await sync(db)
 const ts=now()
 const [state,window,events]=await db.batch([
  db.prepare('SELECT * FROM mriya_sync WHERE id=1'),
  db.prepare('SELECT seconds-seconds%60 AS minute,count(*) AS total,sum(ok) AS success,count(fee) AS detailed FROM mriya_events WHERE seconds>? AND seconds<=? GROUP BY minute ORDER BY minute').bind(ts-WINDOW,ts),
  db.prepare('SELECT '+fields+' FROM mriya_events WHERE seconds>? ORDER BY seconds DESC,slot DESC,idx DESC LIMIT ?').bind(ts-TTL,limit)
 ])
 const s=state.results[0]||{}
 return {wallet:WALLET,provider:'PublicNode',commitment:'finalized',as_of:ts,checked:s.checked||0,started:s.first_seen||0,problem:s.last_error||null,detail_problem:s.detail_error||null,backlog:JSON.parse(s.backlog||'[]').length,window_seconds:WINDOW,retention_days:7,buckets:window.results,events:events.results}
}
const obj=props=>({type:'object',properties:props,additionalProperties:false})
const tools=[
 {name:'mriya_live',description:'Mriya의 최근 확정 거래와 15분간 수집 통계. SOL+WSOL 변화(delta)와 네트워크 수수료(fee)는 lamports 단위입니다. 다른 토큰이 변하면 other=1이며, 미수집 금액은 null입니다. 지갑 증감은 매매 손익을 의미하지 않습니다.',inputSchema:obj({limit:{type:'integer',minimum:1,maximum:100,default:15}})},
 {name:'mriya_status',description:'마지막 수집 시각, 오류, 미처리 구간 및 최근 15분의 확정 거래 통계를 확인합니다. 시각은 UTC Unix 초입니다.',inputSchema:obj({})},
 {name:'mriya_transaction',description:'저장된 Mriya 서명 한 건의 상세 정보를 조회합니다. 다른 지갑 조회와 주문은 지원하지 않습니다.',inputSchema:{...obj({signature:{type:'string',minLength:85,maxLength:88}}),required:['signature']}}
].map(t=>({...t,annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:t.name==='mriya_live'}}))
async function callTool(db,name,args={}){
 if(!args||Array.isArray(args)||typeof args!=='object')throw problem('invalid_arguments')
 const spec=tools.find(t=>t.name===name)
 if(!spec||Object.keys(args).some(k=>!Object.hasOwn(spec.inputSchema.properties,k)))throw problem('invalid_tool_or_arguments')
 if(name==='mriya_status'){const {events,...info}=await snapshot(db,0,false);return info}
 if(name==='mriya_transaction'){
  if(!validSig(args.signature))throw problem('invalid_signature')
  const event=await db.prepare('SELECT '+fields+' FROM mriya_events WHERE signature=? AND seconds>?').bind(args.signature,now()-TTL).first()
  if(!event)throw problem('not_in_cache')
  return event
 }
 const limit=args.limit??15
 if(!Number.isInteger(limit)||limit<1||limit>100)throw problem('invalid_limit')
 return snapshot(db,limit)
}
const json=(obj,status=200)=>Response.json(obj,{status,headers:{'Cache-Control':'no-store'}})
async function mcp(req,db){
 let data
 const err=(code,message)=>json({jsonrpc:'2.0',id:data?.id??null,error:{code,message}})
 try{const raw=await req.text();if(raw.length>16384)return err(-32600,'Request too large');data=JSON.parse(raw)}catch{return err(-32700,'Parse error')}
 if(data?.jsonrpc!=='2.0'||typeof data.method!=='string')return err(-32600,'Invalid request')
 if(data.method.startsWith('notifications/'))return new Response(null,{status:202})
 const ok=result=>json({jsonrpc:'2.0',id:data.id??null,result})
 const capabilities={tools:{}},serverInfo={name:'mriya-solana',version:'2.0.0'}
 switch(data.method){
  case 'server/discover':return ok({supportedVersions:['2026-07-28'],capabilities,serverInfo})
  case 'initialize':return ok({protocolVersion:['2025-03-26','2025-06-18','2025-11-25','2026-07-28'].includes(data.params?.protocolVersion)?data.params.protocolVersion:'2026-07-28',capabilities,serverInfo})
  case 'ping':return ok({})
  case 'tools/list':return ok({tools})
  case 'tools/call':try{
   const result=await callTool(db,data.params?.name,data.params?.arguments)
   return ok({content:[{type:'text',text:JSON.stringify(result)}],structuredContent:result})
  }catch(e){return ok({isError:true,content:[{type:'text',text:e.codeName||'Unavailable'}]})}
  default:return err(-32601,'Method not found')
 }
}
export default {
 async fetch(req,env,ctx){
  const url=new URL(req.url),p=url.pathname
  if(p==='/mcp')return req.method==='POST'?mcp(req,env.DB):new Response(null,{status:405,headers:{Allow:'POST'}})
  if(!['GET','HEAD'].includes(req.method))return new Response(null,{status:405})
  if(p==='/api/live'||p==='/api/saved'){
   try{
    if(p==='/api/saved')return json(await snapshot(env.DB,100,false))
    const active=callTool(env.DB,'mriya_live',{limit:100})
    ctx?.waitUntil(active.catch(()=>{}))
    return json(await active)
   }
   catch(e){return json({error:'storage_unavailable'},503)}
  }
  const asset=files[p==='/'?'/index.html':p]
  if(!asset)return new Response('Not found',{status:404})
  const [type,compressed,b64]=asset
  const headers={'Content-Type':type,'Cache-Control':type.startsWith('font/')?'public,max-age=86400':'no-cache','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}
  if(req.method==='HEAD')return new Response(null,{headers})
  const bytes=Uint8Array.from(atob(b64),x=>x.charCodeAt(0))
  return new Response(compressed?new Response(bytes).body.pipeThrough(new DecompressionStream('gzip')):bytes,{headers})
 }
}
