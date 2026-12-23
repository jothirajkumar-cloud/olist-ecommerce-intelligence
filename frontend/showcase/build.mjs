// Build the offline entry only. The local dashboard and its API client have separate entry points.
import {build} from 'vite'
import * as fs from 'node:fs'
import {fileURLToPath} from 'node:url'
import {createRequire} from 'node:module'
const require = createRequire(import.meta.url)
process.chdir(fileURLToPath(new URL('../', import.meta.url)))
const compiled = await build({
  configFile:false, publicDir:false, envFile:false, logLevel:'error',
  define:{'process.env.NODE_ENV':'"production"'},
  build:{
    target:'es2020', cssCodeSplit:false, assetsInlineLimit:300000, write:false, modulePreload:false,
    rolldownOptions:{input:'showcase/index.tsx',output:{codeSplitting:false,format:'iife'}}
  }
})
const output = compiled.output
const js = output.filter(file => file.type==='chunk')
const css = output.filter(file => file.fileName.endsWith('.css'))
if (js.length !== 1 || css.length !== 1 || output.length !== 2) throw new Error('The offline bundle must contain just the script and styles')
if (Object.keys(js[0].modules).some(name=>/(?:service\.ts|Access\.tsx|main\.tsx)$/.test(name))) throw new Error('Unexpected dashboard dependency')
const script = js[0].code.replace(/<\/script/gi,'<\\/script')
const licenses = ['CREDITS.md','map-license.md','DM-Sans-license.txt'].map(name=>fs.readFileSync('src/sales-atlas/'+name,'utf8'))
for (const dep of ['react','react-dom','scheduler']) {
  const packagePath=require.resolve(dep+'/package.json',{paths:[require.resolve('react-dom/package.json').replace(/package\.json$/,'')]})
  licenses.push(fs.readFileSync(packagePath.replace(/package\.json$/,'LICENSE'),'utf8'))
}
licenses.push(fs.readFileSync('node_modules/lucide-react/LICENSE','utf8'))
licenses.push(fs.readFileSync('../LICENSE','utf8'))
const html='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
  '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; connect-src \'none\'; img-src data: blob:; font-src data:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'+
  '<title>Olist | E-Commerce Intelligence</title><meta name="description" content="Explore 99,441 Olist orders across Brazil. Compare monthly sales, inspect the delivery delays and see how two AI models performed on a text-to-SQL question."><meta property="og:type" content="website"><meta property="og:title" content="Olist | E-Commerce Intelligence"><meta property="og:description" content="Explore 99,441 Olist orders across Brazil. Compare monthly sales, inspect the delivery delays and see how two AI models performed on a text-to-SQL question."><meta name="theme-color" content="#194dc4"><link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA0MCA0MiI+PHBhdGggZmlsbD0iIzE5NGRjNCIgZD0iTTEgMTEuNCAxOS44LjggMzguNiAxMS40IDIwIDIyek0xIDE1LjMgMTguMiAyNXYxNi41TDEgMzEuN3ptMzcuNiAwTDIxLjggMjV2Ni41bDE2LjgtOS42em0wIDEwLjMtMTYuOCA5LjZ2Ni4zbDE2LjgtOS44eiIvPjwvc3ZnPg=="><style>'+css[0].source+'</style></head><body><div id="root"></div>'+
  '<noscript>Enable JavaScript to open the Olist dashboard and sales atlas.</noscript>'+
  '<script>'+script+'</script><!-- '+licenses.join('\n\n').replaceAll('--','—')+' --></body></html>'
fs.writeFileSync('../index.html',html)
console.log('Wrote the offline walkthrough at the project root.')
