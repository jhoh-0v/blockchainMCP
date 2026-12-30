import {mkdirSync,readFileSync,readdirSync,writeFileSync,copyFileSync} from 'node:fs'
import {gzipSync} from 'node:zlib'
import {extname} from 'node:path'
const types={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.svg':'image/svg+xml','.woff2':'font/woff2','.txt':'text/plain; charset=utf-8','.csv':'text/csv; charset=utf-8'}
const resources={}
for(const filename of readdirSync('public',{recursive:true})){
 const ext=extname(filename)
 if(!types[ext])continue
 const data=readFileSync('public/'+filename)
 const zip=ext!=='.woff2'
 resources['/'+filename.replaceAll('\\','/')]=[types[ext],zip,(zip?gzipSync(data):data).toString('base64')]
}
if(!resources['/index.html']||!resources['/mriya_cycles.csv'])throw Error('Dashboard files missing')
mkdirSync('dist/server',{recursive:true})
mkdirSync('dist/.openai',{recursive:true})
copyFileSync('.openai/hosting.json','dist/.openai/hosting.json')
writeFileSync('dist/server/index.js','const files='+JSON.stringify(resources)+';\n'+readFileSync('worker/index.mjs','utf8'))
console.log('Embedded static resources:',Object.keys(resources).length)
