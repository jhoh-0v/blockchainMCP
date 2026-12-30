import { DatabaseSync } from 'node:sqlite'
import {readFileSync} from 'node:fs'
import {createServer} from 'node:http'
import service from './dist/server/index.js'
import assert from 'node:assert/strict'
const conn=new DatabaseSync(':memory:')
conn.exec(readFileSync('drizzle/0000_mriya.sql','utf8'))
function sql(text,args=[]){
 const stmt=conn.prepare(text)
 return {bind:(...params)=>sql(text,params),first:async()=>stmt.get(...args),all:async()=>({results:stmt.all(...args)}),run:async()=>stmt.run(...args)}
}
const env={DB:{prepare:sql,batch:async ops=>{
 conn.exec('BEGIN')
 try{const r=await Promise.all(ops.map(o=>o.all()));conn.exec('COMMIT');return r}
 catch(e){conn.exec('ROLLBACK');throw e}
}}}
const call=(url,init)=>service.fetch(new Request('http://localhost'+url,init),env)
const testMcp=async(method,params={})=>(await call('/mcp',{method:'POST',body:JSON.stringify({jsonrpc:'2.0',id:12,method,params})})).json()
assert.equal((await testMcp('tools/list')).result.tools.length,3)
assert.equal((await testMcp('tools/call',{name:'mriya_live',arguments:{limit:200}})).result.isError,true)
assert.equal((await testMcp('tools/call',{name:'mriya_status'})).result.structuredContent.checked,0)
assert.equal((await (await call('/mriya_cycles.csv')).text()).trim().split('\n').length,968)
if(process.argv.includes('--test')){
 const sig='g'.repeat(87),now=Math.floor(Date.now()/1000)
 globalThis.fetch=async (url,opts)=>{
   assert.equal(url,'https://solana-rpc.publicnode.com')
   const body=JSON.parse(opts.body)
   if(body.method==='getSignaturesForAddress')return Response.json({result:[{slot:12345,blockTime:now,signature:sig,confirmationStatus:'finalized',err:null}]})
   return Response.json({id:0,result:{slot:12345,transaction:{signatures:[sig],message:{accountKeys:['MriyaNN8TMp6qRWjfr723PK7xgQK7yCt7Kg2v2PQu7X'],instructions:[]}},meta:{fee:5000,err:null,preBalances:[15000],postBalances:[10000],preTokenBalances:[],postTokenBalances:[{owner:'MriyaNN8TMp6qRWjfr723PK7xgQK7yCt7Kg2v2PQu7X',mint:'So11111111111111111111111111111111111111112',uiTokenAmount:{amount:'1000000000'}}]}}})
 }
 const snapshot=async()=>(await call('/api/live')).json()
 const info=await snapshot()
 assert.equal(info.events[0].delta,999995000)
 conn.exec('update mriya_sync set lease=0')
 assert.equal((await snapshot()).events.length,1)
 const read=(await testMcp('tools/call',{name:'mriya_transaction',arguments:{signature:sig}})).result
 assert.equal(read.structuredContent.delta,999995000)
 globalThis.fetch=async()=>new Response(null,{status:429})
 conn.exec('update mriya_sync set lease=0')
 const failed=await snapshot()
 assert.equal(failed.problem,'http_429')
 assert.equal(failed.events.length,1)
 console.log('Verified dashboard assets, MCP, SOL + WSOL, deduplication and rate limiting')
}else{
 createServer(async(req,res)=>{
  try{
   const chunks=[];for await(const c of req)chunks.push(c)
   const r=await call(req.url,{method:req.method,body:chunks.length?Buffer.concat(chunks):undefined})
   res.writeHead(r.status,Object.fromEntries(r.headers));res.end(Buffer.from(await r.arrayBuffer()))
  }catch(e){console.log(e.message);res.writeHead(500);res.end()}
 }).listen(48192,'127.0.0.1',()=>console.log('http://127.0.0.1:48192/'))
}
