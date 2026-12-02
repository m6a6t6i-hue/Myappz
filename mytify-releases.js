(function(root){
'use strict';
const base='https://github.com/m6a6t6i-hue/Mytify/releases/download/', keys=['mytify-windows','mytify-android'];
const version=v=>typeof v==='string'&&/^\d+\.\d+\.\d+$/.test(v)?v.split('.').map(Number):null;
function compare(a,b){const x=version(a),y=version(b);if(!x)return y?-1:0;if(!y)return 1;for(let i=0;i<3;i++)if(x[i]!==y[i])return x[i]>y[i]?1:-1;return 0}
function valid(key,v){if(!keys.includes(key)||!v||!version(v.version)||! /^[a-f0-9]{64}$/.test(v.sha256||'')||! /^[a-f0-9]{40}$/.test(v.commit||''))return false;
const platform=key.slice(7),file='Mytify-'+v.version+(platform==='android'?'-arm64.apk':'-Setup.exe');return v.file===file&&v.url===base+'build-'+platform+'-'+v.version+'-'+v.commit+'/'+file}
function choose(key,a,b){if(!valid(key,a))return valid(key,b)?b:null;if(!valid(key,b))return a;const cmp=compare(a.version,b.version);return cmp?cmp>0?a:b:(Date.parse(b.date)||0)>(Date.parse(a.date)||0)?b:a}
function parse(releases){const result={};for(const r of releases){if(!r||r.draft!==false||r.prerelease!==false)continue;const match=/^build-(android|windows)-(\d+\.\d+\.\d+)-([a-f0-9]{40})$/.exec(r.tag_name||'');if(!match)continue;
const [,platform,v,commit]=match,key='mytify-'+platform,file='Mytify-'+v+(platform==='android'?'-arm64.apk':'-Setup.exe'),url=base+r.tag_name+'/'+file;
const a=(r.assets||[]).find(a=>a&&a.name===file&&a.state==='uploaded'&&a.size>0&&a.browser_download_url===url&&/^sha256:[a-f0-9]{64}$/.test(a.digest||''));if(a)result[key]=choose(key,result[key],{version:v,commit,file,url,sha256:a.digest.slice(7),date:a.updated_at||r.published_at})}return result}
function merge(a,b){const result={};for(const key of keys){const row=choose(key,a?.[key],b?.[key]);if(row)result[key]=row}return result}
function forDisplay(key,mirrored,published){return valid(key,published)&&compare(published.version,mirrored?.version)>=0?published:null}
async function get(url){const r=await fetch(url,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error('Release lookup: '+r.status);return r.json()}
async function refresh(onUpdate){let best={};const accept=rows=>{best=merge(best,rows);onUpdate(best)};await Promise.allSettled([get('/mytify-releases.json').then(accept),(async()=>{for(let page=1;page<=10;page++){const rows=await get('https://api.github.com/repos/m6a6t6i-hue/Mytify/releases?per_page=100&page='+page);if(!Array.isArray(rows))throw Error('Invalid release response');accept(parse(rows));if(rows.length<100)break}})()])}
const api={parse,merge,valid,forDisplay,refresh};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.MytifyReleases=api;
})(globalThis);
