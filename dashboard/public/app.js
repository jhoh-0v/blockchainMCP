'use strict'
const $=id=>document.getElementById(id), iconPaths={
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 list:'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
 sliders:'M3 6h5m4 0h9M3 12h11m4 0h3M3 18h4m4 0h10M8 4h4v4H8zM14 10h4v4h-4zM7 16h4v4H7z',
 copy:'M9 8h10a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2zM4 16H3V5a2 2 0 0 1 2-2h11v2',
 down:'m6 9 6 6 6-6',right:'m9 6 6 6-6 6',left:'m15 6-6 6 6 6',
 cal:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2zM7 3v4m10-4v4M3 10h18',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
 info:'M12 21a9 9 0 1 1 0-18 9 9 0 1 1 0 18M12 11v5m0-9v.5',
 filter:'M3 6h18M6 12h12M9 18h6', search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5',
 x:'m6 6 12 12M6 18 18 6',reset:'M4 10a8 8 0 1 1 1.5 7M4 4v6h6',sort:'M8 20V4M4 8l4-4 4 4m4-4v16m-4-4 4 4 4-4',
 asc:'M12 20V4m-6 6 6-6 6 6',desc:'M12 4v16m-6-6 6 6 6-6',
 trend:'M2 18 9 11l4 4 9-10m-7 0h7v7',swap:'M3 7h17l-4-4M21 17H4l4 4',
 bars:'M4 20V9m5 11V4m6 16V12m5 8V7',target:'M12 21a9 9 0 1 1 9-9 9 9 0 0 1-9 9zM12 17a5 5 0 1 1 5-5 5 5 0 0 1-5 5zM12 12l9-9m-4 1v3h3',
}
function icon(name){
 let body=`<path d="${iconPaths[name]||''}"/>`
 if(name==='sol')body='<defs><linearGradient id="solcolor" x1=".1" x2=".9" y1="1" y2="0"><stop stop-color="#ac42ff"/><stop offset="1" stop-color="#25ffb5"/></linearGradient></defs><path stroke="none" fill="url(#solcolor)" d="M5 3h18l-4 4H1zm-4 7h18l4 4H5zm4 7h18l-4 4H1z"/>'
 if(name==='github')body='<path stroke="none" fill="currentColor" d="M12 .6a11.6 11.6 0 0 0-3.66 22.61c.58.11.79-.25.79-.56v-2.18c-3.23.7-3.91-1.37-3.91-1.37-.53-1.35-1.29-1.7-1.29-1.7-1.05-.72.08-.71.08-.71 1.16.08 1.77 1.2 1.77 1.2 1.04 1.78 2.72 1.27 3.39.97.1-.75.4-1.27.74-1.56-2.58-.29-5.29-1.29-5.29-5.74 0-1.27.45-2.31 1.2-3.12-.12-.29-.52-1.47.12-3.08 0 0 .97-.31 3.19 1.19a11 11 0 0 1 5.8 0c2.22-1.5 3.19-1.19 3.19-1.19.64 1.61.24 2.79.12 3.08.75.81 1.2 1.85 1.2 3.12 0 4.46-2.72 5.44-5.31 5.73.42.36.79 1.07.79 2.16v3.2c0 .31.21.68.8.56A11.6 11.6 0 0 0 12 .6Z"/>'
 return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">${body}</svg>`
}
document.querySelectorAll('[data-icon]').forEach(e=>e.innerHTML=icon(e.dataset.icon))
const venues={pump:'PumpSwap',dlmm:'Meteora DLMM',orca:'Orca',clmm:'Raydium CLMM',pro:'DLMM Pro',damm:'DAMM v2',cpmm:'Raydium CPMM'}
const colors=['#9673ff','#4b9cff','#42d3b3','#ffae5b','#61667f']
const dec=(x,n=0)=>Number(x).toLocaleString('en-US',{minimumFractionDigits:n,maximumFractionDigits:n})
const sum=(a,k)=>a.reduce((n,r)=>n+r[k],0)
const med=(a,k)=>{const ns=a.map(x=>x[k]).sort((a,b)=>a-b);return ns.length?(ns[Math.floor(ns.length/2)]+ns[Math.ceil(ns.length/2)-1])/2:0}
const day=s=>s.slice(5,10).replace('-','.')
const printDate=s=>s.slice(0,10).replaceAll('-','.')
const short=(s,n=6)=>s.slice(0,n)+'…'+s.slice(-5)
const won=n=>dec(n)+'원'
const fmt=(x,d=2)=>unit==='SOL'?dec(x,d)+' SOL':won(x)
const A='2026-11-30',B='2026-12-29',wallet='MriyaNN8TMp6qRWjfr723PK7xgQK7yCt7Kg2v2PQu7X'
let from=A,to=B,unit='SOL',mode='daily',tab='overview',records=[],rows=[],shown=[],days=[],columns=[],selectedDay='',venue='',order='net',reverse=true,page=1,focusDay=0,version='extended',simRows=[],ready=false
let selectedBase='',timeout
const defaults={money:50,cost:20,limit:10,delay:1},sim={...defaults}
function showToast(text){clearTimeout(timeout);$('toast').textContent=text;$('toast').className='visible';timeout=setTimeout(()=>$('toast').className='',2200)}
function parse(raw){
 const [head,...lines]=raw.replace(/^\uFEFF/,'').trim().split(/\r?\n/);columns=head.split(',')
 return lines.map(line=>{
  // This fixed CSV has no embedded commas or multiline fields.
  const values=line.split(',')
  if(values.length!==columns.length)throw Error('잘못된 CSV 열')
  const x=Object.fromEntries(columns.map((k,i)=>[k,values[i]])),dex=x.route.split('>')
  const r={date:x.time_kst.slice(0,10),amount:+x.net_sol,krw:+x.net_krw,cash:+x.required_krw,principal:+x.principal_krw,gap:x.entry_gap===''?null:+x.entry_gap,slot:+x.slot,entry:x.entry,sig:x.signature,first:dex[0],dex,raw:x,line,test:!!x.v19}
  for(const k of ['v19','extended','exit_verified','budget','conditional_match','paired_transfer'])r[k]=x[k]==='True'
  r.match=r.conditional_match
  r.search=[x.time_kst,x.slot,r.sig,x.trigger,x.route,...dex.map(d=>venues[d]),x.pools].join(' ').toLowerCase()
  return r
 })
}
function logo(d){
 const path=d==='pump'?'<g transform="rotate(40 12 12)"><rect x="6.5" y="1" width="11" height="22" rx="5.5" fill="#f4f5f7"/><path fill="#45d08a" d="M6.5 12h11v5.5a5.5 5.5 0 0 1-11 0z"/><path stroke="#188756" stroke-width="1.2" d="M6.5 12h11"/></g>':d==='orca'?'<circle cx="12" cy="12" r="11" fill="#ffdf66"/><path d="M3 14Q8 4 18 10l3-3q1 12-14 10" fill="#161724"/><ellipse cx="11" cy="13" rx="3" ry="1.5" fill="white"/>':['cpmm','clmm'].includes(d)?'<path stroke="#72beff" stroke-width="2" d="m12 2 9 5v10l-9 5-9-5V7Z"/><path d="M8 17V7h5a3 3 0 0 1 0 6H8m5 0 4 4" stroke="#c1afff" stroke-width="1.7"/>':'<circle fill="#28223c" cx="12" cy="12" r="11.5"/><path d="M2 16 11 4l-3 9 10-9-6 10 10-7-9 13 2-7-10 7 4-9z" fill="#fa8569"/><path d="m6 19 12-8-5 9 1-5Z" fill="#c891ff"/>'
 return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none">${path}</svg>`
}
function route(parts,full=false){
 const name=d=>({dlmm:'DLMM',clmm:'CLMM',cpmm:'CPMM'}[d]||venues[d])
 return `<span class="route" title="${parts.map(d=>venues[d]).join(' → ')}">${parts.slice(0,full?undefined:2).map(d=>`<span class="venue">${logo(d)}${name(d)}</span>`).join('<i>'+icon('right')+'</i>')}${!full&&parts.length>2?'<small>+'+(parts.length-2)+'</small>':''}</span>`
}
function linePath(points){
 if(!points.length)return ''
 let d='M'+points[0].join(',')
 points.slice(1).forEach(([x,y],i)=>{
  let [a,b]=points[i],z=(x-a)*.32
  let g=i===0?0:(y-points[i-1][1])/6,h=i+2>=points.length?0:(points[i+2][1]-b)/6
  let clamp=v=>Math.min(Math.max(y,b),Math.max(Math.min(y,b),v))
  d+=`C${a+z} ${clamp(b+g)} ${x-z} ${clamp(y-h)} ${x} ${y}`
 });return d
}
function spark(ns,i,color){
 const max=Math.max(...ns),min=Math.min(...ns)
 let pts=ns.map((n,j)=>[1+98*j/Math.max(ns.length-1,1),36-31*(n-min)/(max-min||1)])
 if(pts.length<2)pts=[[1,24],[99,24]]
 const path=linePath(pts)
 return `<svg class="spark" viewBox="0 0 100 44" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="g${i}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".32"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><path d="${path} L99 44H1Z" fill="url(#g${i})"/><path d="${path}" fill="none" stroke="${color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>`
}
function stats(){
 const sol=unit==='SOL',u=sol?'SOL':'원',co=rows.filter(x=>x.test),hit=co.filter(x=>x.extended).length
 let n=0,h=0
 const rates=days.map(d=>{n+=d.test;h+=d.hits;return n?100*h/n:null}).filter(v=>v!=null)
 const cards=[
 ['trend','표본 순수익 합계',dec(sum(rows,'net'),sol?2:0),u,'#a88aff',days.map(d=>d.total)],
 ['swap','거래 건수',dec(rows.length),'건','#60afff',days.map(d=>d.count)],
 ['bars','거래당 순수익 중앙값',dec(med(rows,'net'),sol?2:0),u,'#46d9b5',days.map(d=>d.median)],
 ['target','개선 B형 포착률',co.length?dec(100*hit/co.length,1):'—',co.length?'%':'','#ffae68',rates]]
 $('stats').innerHTML=cards.map(([ic,label,value,suffix,color,ns],i)=>`<article class="stat panel" style="--tone:${color}"><div class="statlabel"><i>${icon(ic)}</i>${label}${i===3?`<button class="help" title="비교 가능 ${co.length}건 중 ${hit}건 포착" aria-label="비교 가능 ${co.length}건 중 ${hit}건 포착. 분석 기준 보기" data-method>${icon('info')}</button>`:''}</div><div class="value">${value}<span>${suffix}</span></div>${spark(ns,i,color)}</article>`).join('')
}
let chartPoints=[]
function draw(){
 if(tab!=='overview'||!ready)return
 const field=mode==='daily'?'total':'running',nums=days.map(d=>d[field])
 const plot=$('plot'),w=plot.clientWidth,height=plot.clientHeight
 if(!w||!height)return
 const L=unit==='SOL'?42:69,R=w-15,top=14,bt=height-32,peak=Math.max(...nums)
 const raw=(peak||1)/5,mag=10**Math.floor(Math.log10(raw)),step=([1,1.2,1.5,2,2.5,3,4,5,6,8,10].find(x=>x>=raw/mag)||10)*mag
 const full=step*5
 const xp=i=>days.length===1?(L+R)/2:L+i*(R-L)/(days.length-1),yp=n=>bt-(bt-top)*n/full
 chartPoints=nums.map((n,i)=>[xp(i),yp(n)])
 const path=linePath(chartPoints),f=chartPoints[0],l=chartPoints.at(-1)
 let ticks=''
 for(let i=0;i<=5;i++){
  const n=step*i,y=yp(n),num=unit==='SOL'?dec(n,n%1?1:0):(n?dec(n/1e4,n%10000?1:0)+'만':'0')
  ticks+=`<path class="dash" d="M${L} ${y}H${R}"/><text class="tick" x="${L-12}" y="${y+4}" text-anchor="end">${num}</text>`
 }
 const numLabels=Math.max(2,Math.min(8,Math.floor((R-L)/70)+1,days.length))
 for(let i=0;i<(days.length===1?1:numLabels);i++){
  const j=Math.round(i*(days.length-1)/(numLabels-1))
  ticks+=`<text class="tick" x="${xp(j)}" y="${bt+25}" text-anchor="middle">${day(days[j].date)}</text>`
 }
 plot.innerHTML=`<svg class="plotSVG" viewBox="0 0 ${w} ${height}" role="img" aria-label="${mode==='daily'?'일별':'누적'} 순수익, 최고 ${fmt(peak)}"><defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="#8960ff" stop-opacity=".46"/><stop offset="1" stop-color="#8765ff" stop-opacity=".025"/></linearGradient></defs>${ticks}<path d="${path} L${l[0]} ${bt} L${f[0]} ${bt}Z" fill="url(#fill)"/><path d="${path}" stroke="#a082ff" fill="none" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/><g id="marker"></g></svg><div class="tip" id="tip"></div>`
 $('axisUnit').textContent=unit
 const near=e=>Math.max(0,Math.min(days.length-1,Math.round((e.clientX-plot.getBoundingClientRect().left-L)/(R-L)*(days.length-1))))
 plot.onpointermove=e=>highlight(near(e))
 plot.onpointerleave=()=>highlight(nums.indexOf(peak))
 plot.onclick=e=>pickDay(near(e))
 plot.onkeydown=e=>{if(e.key==='Enter')pickDay(focusDay);if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();highlight(Math.min(days.length-1,Math.max(0,focusDay+(e.key==='ArrowLeft'?-1:1))))}}
 highlight(nums.indexOf(peak))
 function highlight(idx){
  focusDay=idx
  const [x,y]=chartPoints[idx],tip=$('tip')
  $('marker').innerHTML=`<path class="guide" d="M${x} ${y}V${bt}"/><circle cx="${x}" cy="${y}" r="11" fill="#a282ff38"/><circle cx="${x}" cy="${y}" r="5" stroke="#ded4ff" stroke-width="2" fill="#8d63ff"/>`
  tip.innerHTML=`<span>${day(days[idx].date)} · ${mode==='daily'?days[idx].count+'건':'누적'}</span><b>${fmt(nums[idx])}</b>`
  tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x+tip.offsetWidth+16<w?x+15:x-tip.offsetWidth-15))+'px'
  tip.style.top=Math.min(bt-tip.offsetHeight,Math.max(0,y-16))+'px'
 }
}
function pickDay(i){selectedDay=days[i].date;jumpToList()}
function pie(){
 const keys=['pump','dlmm','orca','clmm','other'],c=2*Math.PI*78
 const names={...venues,other:'기타'}
 const groups=keys.map(k=>({name:names[k],key:k,n:rows.filter(x=>group(x)===k).length}))
 let pos=0
 const arcs=groups.map(({n,key},i)=>{
  const d=n*c/rows.length,gap=Math.min(4,d*.15),start=pos;pos+=d
  return n?`<circle class="arc" data-part="${key}" r="78" cx="94" cy="94" stroke="${colors[i]}" stroke-width="21" stroke-dasharray="${d-gap} ${c-d+gap}" stroke-dashoffset="${-start-gap/2}" />`:''
 }).join('')
 $('pie').innerHTML=`<div class="ring"><svg viewBox="0 0 188 188" fill="none" aria-hidden="true">${arcs}</svg><div class="inner"><b>${dec(rows.length)}</b><small>전체 거래</small></div></div><div class="legend">${groups.map(({n,key,name},i)=>`<button style="--tone:${colors[i]}" data-part="${key}" title="${name} ${n}건 보기" ${n?'':'disabled'}><span>${name}</span><b>${dec(n*100/rows.length,1)}%</b></button>`).join('')}</div>`
 const counts={};for(const r of rows)counts[r.raw.route]=(counts[r.raw.route]||0)+1
 const [key,n]=Object.entries(counts).sort((a,b)=>b[1]-a[1])[0]
 $('favRoute').innerHTML=`<span>최다 경로</span><button data-fav="${key}">${route(key.split('>'))}</button><b>${dec(100*n/rows.length,1)}%</b>`
 document.querySelectorAll('[data-part]').forEach(el=>{
  const key=el.dataset.part,item=groups.find(g=>g.key===key),arc=document.querySelector(`.arc[data-part="${key}"]`)
  el.onmouseenter=()=>{arc?.classList.add('over');document.querySelector('.inner').innerHTML=`<b>${item.n}</b><small>${dec(item.n*100/rows.length,1)}%</small>`}
  el.onmouseleave=()=>{arc?.classList.remove('over');document.querySelector('.inner').innerHTML=`<b>${rows.length}</b><small>전체 거래</small>`}
  el.onclick=()=>{venue=key;selectedBase='';jumpToList()}
 })
 $('favRoute').querySelector('button').onclick=()=>{selectedBase=key;venue='';jumpToList()}
}
function group(r){return ['pump','dlmm','orca','clmm'].includes(r.first)?r.first:'other'}
function jumpToList(){page=1;$('filter').value='all';$('q').value='';renderTable();$('ledger').scrollIntoView({behavior:'smooth',block:'start'})}
const labels={pump:'PumpSwap',dlmm:'Meteora DLMM',orca:'Orca',clmm:'Raydium CLMM',other:'기타'}
const headers=[['time','거래 일시 (KST)'],['slot','슬롯'],['','거래 경로'],['net','순수익'],['cash','필요 자본'],['','B형 판정'],['','']]
function status(r){
 if(r.match)return ['조건부 후보','yes']
 if(!r.test)return ['평가 제외','']
 if(!r.extended)return ['미포착','']
 if(r.gap<1)return ['동일 엔트리','maybe']
 if(!r.budget)return ['자본금 초과','maybe']
 return ['호가 미검증','violet']
}
function clearList(){page=1;venue='';selectedBase='';selectedDay='';$('q').value='';$('filter').value='all'}
function renderTable(){
 const q=$('q').value.trim().toLowerCase(),flt=$('filter').value,simMode=tab==='strategy'
 const base=simMode?simRows:rows
 shown=base.filter(r=>(!selectedDay||r.date===selectedDay)&&(!venue||group(r)===venue)&&(!selectedBase||r.raw.route===selectedBase)&&(!q||r.search.includes(q))&&(flt==='all'||r[flt]))
 shown.sort((a,b)=>(reverse?-1:1)*(order==='time'?a.raw.time_kst.localeCompare(b.raw.time_kst)||a.slot-b.slot||a.raw.idx-b.raw.idx:a[order]-b[order]))
 $('chips').innerHTML=[['date',selectedDay&&printDate(selectedDay)],['venue',venue&&labels[venue]],['path',selectedBase&&selectedBase.split('>').map(d=>venues[d]).join(' · ')]].map(([tag,x])=>x?`<button data-clear="${tag}">${x} ${icon('x')}</button>`:'').join('')
 $('count').textContent=dec(shown.length)+'건'
 $('tblname').textContent=simMode?'조건 통과 거래':'거래 내역'
 $('filter').parentElement.hidden=simMode
 $('thead').innerHTML='<tr>'+headers.map(([k,s],i)=>`<th scope="col" class="${i===5?'mid':[3,4].includes(i)?'num':''}" ${k===order?'aria-sort="'+(reverse?'descending':'ascending')+'"':''}>${k?`<button data-sort="${k}">${s}${icon(k===order?reverse?'desc':'asc':'sort')}</button>`:i===5&&simMode?'시뮬레이션':s}</th>`).join('')+'</tr>'
 const size=tab==='trades'?20:10,last=Math.ceil(shown.length/size),n1=(page-1)*size,n2=Math.min(page*size,shown.length)
 $('tbody').innerHTML=shown.slice(n1,n2).map((r,i)=>{
  const [text,cls]=simMode?['조건 통과','yes']:status(r)
  return `<tr data-sig="${n1+i}"><td><b>${day(r.date)}</b><span class="hour">${r.raw.time_kst.slice(11,19)}</span></td><td class="slot">${r.slot}</td><td>${route(r.dex)}</td><td class="num gain">+${fmt(r.net,4)}</td><td class="num">${won(r.cash)}</td><td class="mid"><span class="status ${cls}" title="${r.raw.reason}">${text}</span></td><td class="more"><button aria-label="슬롯 ${r.slot}의 ${r.raw.idx}번 거래 상세">${icon('right')}</button></td></tr>`
 }).join('')
 $('empty').hidden=!!shown.length
 $('empty').innerHTML=!base.length&&simMode?'모든 조건을 통과한 거래가 없습니다. 자본금과 주문 상한을 조정해 보세요.':'검색 조건에 맞는 거래가 없습니다.<button class="action" id="undo">필터 초기화</button>'
 $('showing').textContent=shown.length?`${dec(n1+1)}–${dec(n2)} / ${dec(shown.length)}건`:'0건'
 const btn=(p,t,lab)=>`<button aria-label="${lab||p+'페이지'}" data-page="${p}" ${p===page?'aria-current="page"':''} ${p<1||p>last?'disabled':''}>${t||p}</button>`
 const pages=[]
 for(let i=1;i<=last;i++){if(i===1||i===last||Math.abs(i-page)<=1)pages.push(btn(i));else if(pages.at(-1)!=='…')pages.push('…')}
 $('pages').innerHTML=last>1?btn(page-1,icon('left'),'이전 페이지')+pages.join('')+btn(page+1,icon('right'),'다음 페이지'):''
 $('export').disabled=!shown.length
}
function detail(r){
 const x=r.raw
 const kv=(k,v)=>`<div class="keyline"><span>${k}</span><strong>${v}</strong></div>`
 const link=(k,s,t='tx')=>`<a class="detaillink" target="_blank" rel="noopener" href="https://solscan.io/${t}/${s}">${k} <code>${short(s,10)}</code></a>`
 $('detail').innerHTML=`<div class="dialoghead"><h2 id="detailTitle">거래 상세</h2><button data-close aria-label="닫기">${icon('x')}</button></div>
 <small>${printDate(r.date)} ${x.time_kst.slice(11,19)} KST</small>
 <div class="detailgain">+${dec(r.amount,9)} SOL</div>
 <small>당시 환산액 ${won(r.krw)} · 1 SOL = ${won(Math.round(+x.krw_per_sol))}</small>
 <div class="detailblock">${kv('슬롯 / 거래 순번',r.slot+' / '+x.idx)}<div class="keyline"><span>거래 경로</span>${route(r.dex,true)}</div>${kv('매수 원금',won(r.principal))}${kv('네트워크 수수료',dec(+x.fee_sol,9)+' SOL')}${kv('필요 자본',won(r.cash))}</div>
 <div class="detailblock">${kv('선행 거래와의 간격',r.gap==null?'미확인':r.gap+' 엔트리')}${kv('기존 B형 / 개선 B형',r.test?[r.v19,r.extended].map(v=>v?'포착':'미포착').join(' / '):'평가 제외')}${kv('기본 조건 판정',x.reason)}${tab==='strategy'?kv('현재 시뮬레이션','조건 통과'):''}</div>
 <div class="detailblock">${link('Solscan 거래',r.sig)}${x.trigger?link('선행 거래 후보',x.trigger):''}${x.pools.split('|').map((p,i)=>link(venues[r.dex[i]]+' 풀',p,'account')).join('')}</div><button class="btn" id="copySig">${icon('copy')}거래 서명 복사</button>`
 $('copySig').onclick=()=>copy(r.sig,$('copySig'))
 $('detail').showModal()
}
const controls=[['money','자본금',1,500,'만 원'],['limit','주문 상한',1,500,'만 원'],['cost','월 인프라 비용',0,100,'만 원'],['delay','최소 엔트리 간격',1,25,'개']]
function initParams(){
 $('params').innerHTML=controls.map(([k,title,min,max,u])=>`<div class="param"><div class="keyline"><label for="n${k}">${title}</label><span><input id="n${k}" type="number" min="${min}" max="${max}" value="${sim[k]}">${u}</span></div><input id="r${k}" type="range" min="${min}" max="${max}" value="${sim[k]}" aria-label="${title} (${u})"></div>`).join('')
 for(const [k,,min,max] of controls){
  const number=$('n'+k),range=$('r'+k)
  range.oninput=()=>{number.value=range.value;sim[k]=+range.value;simulate()}
  number.oninput=()=>{if(number.value!==''&&number.validity.valid){sim[k]=+number.value;range.value=sim[k];simulate()}}
  number.onchange=()=>{number.value=number.value===''?sim[k]:Math.min(max,Math.max(min,Math.round(number.value)));number.oninput()}
 }
}
function simulate(){
 const pool=rows.filter(x=>x.test),det=pool.filter(x=>x[version]),timed=det.filter(x=>x.gap>=sim.delay),funded=timed.filter(x=>x.cash<=sim.money*1e4&&!x.paired_transfer),quoted=funded.filter(x=>x.exit_verified)
 simRows=quoted.filter(x=>x.principal<=sim.limit*1e4)
 document.querySelectorAll('[data-v]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===version))
 $('funnel').innerHTML=[['전략 비교 가능',pool],['후보 포착',det],['엔트리 간격 충족',timed],['자본금 이내',funded],['매도 호가 검산 일치',quoted],['주문 상한 이내',simRows]].map(([lab,list])=>`<div class="frow"><div class="keyline"><span>${lab}</span><strong>${list.length}건</strong></div><div class="meter"><div style="width:${100*list.length/(pool.length||1)}%"></div></div></div>`).join('')
 const amount=sum(simRows,'krw'),net=amount-sim.cost*1e4
 $('estimate').innerHTML=`<div><small>통과 거래 순수익 합계</small><b>${unit==='SOL'?fmt(sum(simRows,'amount'),4):won(amount)}</b></div><div><small>인프라 비용 차감 후 가정</small><b class="${net>=0?'profit':'loss'}">${net>0?'+':''}${won(net)}</b></div>`
 page=1;renderTable()
}
function refresh(){
 if(!ready)return
 $('dates').querySelector('span').textContent=printDate(from)+' – '+day(to)
 rows=records.filter(r=>r.date>=from&&r.date<=to)
 rows.forEach(r=>r.net=unit==='SOL'?r.amount:r.krw)
 let running=0
 days=[...new Set(rows.map(x=>x.date))].sort().map(date=>{
  const a=rows.filter(x=>x.date===date),total=sum(a,'net');running+=total
  return {date,count:a.length,total,running,median:med(a,'net'),test:a.filter(x=>x.test).length,hits:a.filter(x=>x.extended).length}
 })
 $('dashboard').hidden=tab!=='overview';$('simulation').hidden=tab!=='strategy';$('ledger').hidden=false
 if(tab==='overview'){stats();draw();pie()}
 if(tab==='strategy')simulate();else renderTable()
}
function navigate(){
 tab=['strategy','trades','live'].includes(location.hash.slice(1))?location.hash.slice(1):'overview'
 $('past').hidden=tab==='live';$('realtime').hidden=tab!=='live';$('livebar').hidden=tab!=='overview'
 document.body.classList.toggle('liveMode',tab==='live')
 document.querySelectorAll('[data-tab]').forEach(a=>{a.classList.toggle('active',a.dataset.tab===tab);if(a.dataset.tab===tab)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')})
 $('title').textContent={overview:'Mriya 표본 분석',trades:'거래 탐색기',strategy:'전략 시뮬레이터',live:'실시간 거래'}[tab]
 $('scope').textContent=tab==='strategy'?'B형 전략 · 과거 체결 조건 비교':'순수익 1 SOL 이상 순환 거래 표본'
 clearList();refresh();window.scrollTo(0,0)
}
async function copy(v,e){
 try{await navigator.clipboard.writeText(v);if(e){e.textContent='서명 복사 완료';setTimeout(()=>e.innerHTML=icon('copy')+'거래 서명 복사',1700)}else showToast('지갑 주소를 복사했습니다.')}
 catch{window.prompt('이 주소를 복사하세요.',v)}
}
$('copyWallet').onclick=()=>copy(wallet)
$('dates').onclick=()=>{$('start').value=from;$('end').value=to;$('dateErr').textContent='';$('dateDialog').showModal()}
$('dateForm').onsubmit=e=>{
 e.preventDefault();if($('start').value>$('end').value){$('dateErr').textContent='시작일을 종료일과 같거나 앞선 날짜로 설정하세요.';return}
 from=$('start').value;to=$('end').value;$('dateDialog').close();clearList();refresh()
}
$('currency').onchange=e=>{unit=e.target.value;document.body.classList.toggle('won',unit==='KRW');$('coin').innerHTML=unit==='SOL'?icon('sol'):'₩';refresh()}
$('q').oninput=$('filter').onchange=()=>{page=1;renderTable()}
$('export').onclick=()=>{
 const data=new Blob(['\uFEFF'+columns.join(',')+'\r\n'+shown.map(r=>r.line).join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8;'})
 const link=document.createElement('a');link.href=URL.createObjectURL(data);link.download=`Mriya_${tab}_${from}_${to}_${shown.length}.csv`;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),3000)
}
document.addEventListener('keydown',e=>{if(e.key==='/'&&!['INPUT','SELECT'].includes(e.target.tagName)&&!document.querySelector('dialog[open]')){e.preventDefault();$(tab==='live'?'liveQ':'q').focus()}})
document.addEventListener('click',e=>{
 const hit=s=>e.target.closest(s)
 if(hit('[data-close]'))return hit('dialog').close()
 if(hit('#method,#info,[data-method]'))return $('about').showModal()
 if(hit('[data-n]')){const d=new Date(B);d.setUTCDate(d.getUTCDate()-Number(hit('[data-n]').dataset.n)+1);$('start').value=d.toISOString().slice(0,10);$('end').value=B}
 if(hit('[data-mode]')){mode=hit('[data-mode]').dataset.mode;document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode));draw()}
 if(hit('[data-sort]')){const k=hit('[data-sort]').dataset.sort;reverse=order===k?!reverse:true;order=k;page=1;renderTable()}
 if(hit('[data-page]')){page=+hit('[data-page]').dataset.page;renderTable();$('ledger').scrollIntoView({block:'start'})}
 if(hit('[data-sig]'))detail(shown[+hit('[data-sig]').dataset.sig])
 if(hit('[data-clear]')){const k=hit('[data-clear]').dataset.clear;if(k==='date')selectedDay='';if(k==='venue')venue='';if(k==='path')selectedBase='';page=1;renderTable()}
 if(hit('#undo')){clearList();renderTable()}
 if(hit('[data-v]')){version=hit('[data-v]').dataset.v;simulate()}
 if(hit('#resetSim')){Object.assign(sim,defaults);version='extended';clearList();initParams();simulate()}
 if(hit('#raise')){sim.limit=sim.money;initParams();simulate()}
})
window.onhashchange=navigate
new ResizeObserver(()=>draw()).observe($('plot'))
initParams();navigate()
$('export').disabled=true
fetch('mriya_cycles.csv').then(r=>{if(!r.ok)throw Error(r.status);return r.text()}).then(raw=>{
 records=parse(raw)
 if(records.length!==967||records.some(r=>!Object.hasOwn(venues,r.first)||!Number.isFinite(r.cash)||!Number.isFinite(r.amount)))throw Error('자료 검증 실패')
 ready=true;refresh();$('loading').hidden=true
}).catch(e=>{console.error(e);$('loading').innerHTML='거래 자료를 불러오지 못했습니다. <button class="action" onclick="location.reload()">다시 시도</button>'})
