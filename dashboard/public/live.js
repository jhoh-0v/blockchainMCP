(()=>{
 const el=id=>document.getElementById(id)
 const exchanges={pump:'PumpSwap',dlmm:'DLMM',damm:'DAMM v2',pro:'DLMM Pro',clmm:'CLMM',cpmm:'CPMM',orca:'Orca'}
 let data=null,paused=false,busy=false,offline=false,prior=new Set(),isNew=new Set()
 const date=t=>new Date(t*1000+32400000).toISOString()
 const clock=t=>date(t).slice(11,19)
 const number=n=>n==null?'—':n.toLocaleString('ko-KR')
 const sol=n=>(Math.abs(n)/1e9).toFixed(9).replace(/0+$/,'').replace(/\.$/,'')
 const add=(a,k)=>a.reduce((s,r)=>s+r[k],0)
 function board(){
  const s=data||{buckets:[],events:[]},last=s.events[0]
  const stamp=Math.floor(Date.now()/1000)
  const stale=offline||s.problem||!s.checked||Math.abs(stamp-s.checked)>75
  const good=!stale&&!paused
  const state=paused?'일시 정지':offline?'연결 지연':s.problem?'RPC 지연':!s.checked?'원장 연결 중':stale?'갱신 지연':'실시간'
  document.body.classList.toggle('connected',good)
  el('liveState').textContent=el('feedstate').textContent=state
  const total=add(s.buckets,'total'),ok=add(s.buckets,'success'),details=add(s.buckets,'detailed')
  el('brief').textContent=last?('최근 15분 '+number(total)+'건  ·  성공 '+number(ok)+'건  ·  최신 슬롯 '+last.slot+'  ·  '+clock(last.seconds)+' KST'):(stale&&data||offline?'원장 응답 대기 중 · 자동 재시도':'Mriya의 최신 확정 거래를 조회합니다.')
  el('stamp').textContent=s.checked?'최근 확인 '+date(s.checked).slice(5,10).replace('-','.')+' '+clock(s.checked):'확정 내역 대기 중'
  const msg=[]
  if(stale&&(data||offline))msg.push((s.problem==='http_429'?'공개 RPC 요청 한도에 도달해 잠시 뒤 재시도합니다.':'원장 응답이 지연되고 있습니다.')+' 마지막으로 저장한 내역을 표시합니다.')
  if(s.backlog)msg.push('미수집 구간을 순차 보완하고 있습니다.')
  if(s.detail_problem)msg.push('일부 상세 조회가 지연되고 있습니다.')
  if(paused)msg.push('이 화면의 자동 갱신을 멈췄습니다.')
  el('liveMessage').hidden=!msg.length
  el('liveMessage').textContent=msg.join(' ')
  el('counters').innerHTML=[['최근 15분 거래',total],['성공',ok],['실패',total-ok],['상세 확인',details]].map(([title,n])=>'<article class="panel stat"><div class="statlabel">'+title+'</div><div class="value">'+(s.checked?number(n):'—')+'<span>건</span></div></article>').join('')
  const end=Math.floor((s.as_of||stamp)/60)*60
  const series=Array.from({length:16},(_,i)=>{
   const minute=end-(15-i)*60
   return s.buckets.find(b=>b.minute===minute)||{minute,total:0,success:0}
  })
  const max=Math.max(1,...series.map(b=>b.total))
  el('timeline').innerHTML=series.map((b,i)=>{
   const label=clock(b.minute).slice(0,5),title=label+' · 성공 '+b.success+'건 · 실패 '+(b.total-b.success)+'건'
   return '<div class="column" aria-label="'+title+'" title="'+title+'"><strong>'+(s.checked&&b.total?b.total:'')+'</strong><div style="height:'+((b.total-b.success)/max*105)+'px"></div><div style="height:'+(b.success/max*105)+'px"></div><small>'+(i%3===0?label:'')+'</small></div>'
  }).join('')
  list()
 }
 function list(){
  if(!data)return
  const query=el('liveQ').value.trim().toLowerCase(),f=el('liveFilter').value
  const rows=data.events.filter(r=>(String(r.slot).includes(query)||r.signature.toLowerCase().includes(query))&&({all:true,ok:r.ok,failed:!r.ok,detail:r.fee!=null,plus:r.delta>=1e9})[f])
  el('feedCount').textContent=rows.length+'건'
  el('liveEmpty').hidden=rows.length>0
  el('liveEmpty').textContent=data.checked?'표시할 거래가 없습니다.':'첫 원장 응답을 기다리고 있습니다.'
  el('liveRows').innerHTML=rows.map(r=>{
   const n=r.delta,pending=r.fee==null
   const change=n==null?'조회 대기':(n>0?'+':n<0?'−':'')+sol(n)
   const dexes=(r.venues||'').split(',').filter(k=>Object.hasOwn(exchanges,k)).map(k=>exchanges[k]).join(' · ')
   return '<tr class="'+(isNew.has(r.signature)?'fresh':'')+'"><td>'+date(r.seconds).slice(5,10).replace('-','.')+' <span class="hour">'+clock(r.seconds)+'</span></td><td class="slot">'+r.slot+'</td><td><a href="https://solscan.io/tx/'+r.signature+'" rel="noopener" target="_blank">'+r.signature.slice(0,6)+'…'+r.signature.slice(-5)+'</a></td><td><span class="status '+(r.ok?'yes':'failed')+'">'+(r.ok?'성공':'실패')+'</span></td><td>'+(pending?'—':dexes||'미분류')+'</td><td class="num">'+(pending?'—':sol(r.fee))+'</td><td class="num '+(n>0?'profit':n<0?'loss':'')+'">'+change+(r.other?'<small>타 토큰 변동</small>':'')+'</td></tr>'
  }).join('')
 }
 async function poll(force=false){
  if(busy||(!force&&(paused||document.hidden)))return
  busy=true;el('getFeed').disabled=true;el('getFeed').textContent='조회 중…'
  try{
   const res=await fetch('/api/live',{cache:'no-store',signal:AbortSignal.timeout(28000)})
   if(!res.ok)throw Error('feed unavailable')
   const next=await res.json()
   if(!Array.isArray(next.events)||!next.buckets||next.events.some(t=>!/^[1-9A-HJ-NP-Za-km-z]{85,88}$/.test(t.signature)))throw Error('invalid data')
   isNew=new Set(next.events.filter(x=>prior.size&&!prior.has(x.signature)).map(x=>x.signature))
   prior=new Set(next.events.map(x=>x.signature));data=next;offline=false
  }catch{offline=true}
  finally{busy=false;el('getFeed').disabled=false;el('getFeed').textContent='지금 갱신';board()}
 }
 el('liveQ').oninput=el('liveFilter').onchange=list
 el('pauseFeed').onclick=()=>{paused=!paused;el('pauseFeed').textContent=paused?'자동 갱신 재개':'자동 갱신 중지';board();if(!paused)poll()}
 el('getFeed').onclick=()=>poll(true)
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()})
 window.addEventListener('hashchange',()=>{if(location.hash==='#live')poll()})
 board();poll();setInterval(poll,15000)
})()
