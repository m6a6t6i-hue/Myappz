(()=>{const root=document.documentElement;
 // Bug form: ordinary multipart POST with a separate attachment field for each file.
 const bug=document.getElementById('bug-form'),app=document.getElementById('bug-app'),other=document.getElementById('bug-other'),otherLabel=document.getElementById('bug-other-label'),files=[...bug.querySelectorAll('.report-file')],add=document.getElementById('bug-add-file'),error=document.getElementById('bug-file-error');
 const t=(p,e)=>root.dataset.l==='en'?e:p;
 const updateApp=()=>{const show=app.value==='Other';otherLabel.hidden=!show;other.disabled=!show;other.required=show;};
 const refreshFiles=()=>{for(const r of files){const i=r.querySelector('input'),name=r.querySelector('.report-file-name'),remove=r.querySelector('button');const file=i.files[0];name.textContent=file?file.name+' · '+(file.size/1048576).toFixed(2)+' MB':'';remove.hidden=!file&&r===files[0];i.setAttribute('aria-label',t('Zrzut ekranu ','Screenshot ')+(files.indexOf(r)+1));remove.setAttribute('aria-label',t('Usuń zrzut ekranu','Remove screenshot'));}add.hidden=files.every(r=>!r.hidden);};
 const validateFiles=()=>{const chosen=files.flatMap(r=>r.hidden?[]:[...r.querySelector('input').files]);let msg='';
  if(chosen.some(f=>!(/\.(png|jpe?g|webp)$/i.test(f.name))||f.type&&!['image/png','image/jpeg','image/webp'].includes(f.type)))msg=t('Dołącz tylko obrazy PNG, JPG lub WEBP.','Attach only PNG, JPG or WEBP images.');
  else if(chosen.reduce((n,f)=>n+f.size,0)>10000000)msg=t('Łączny rozmiar zrzutów przekracza 10 MB.','Screenshots exceed 10 MB in total.');
  error.hidden=!msg;error.textContent=msg;return !msg;};
 const bugLang=()=>{for(const o of bug.querySelectorAll('option[data-pl]'))o.textContent=t(o.dataset.pl,o.dataset.en);for(const i of bug.querySelectorAll('[data-placeholder-pl]'))i.placeholder=t(i.dataset.placeholderPl,i.dataset.placeholderEn);refreshFiles();validateFiles();};
 app.addEventListener('change',updateApp);updateApp();
 for(const a of document.querySelectorAll('[data-report-app]'))a.addEventListener('click',()=>{app.value=a.dataset.reportApp;updateApp();});
 add.addEventListener('click',()=>{const r=files.find(r=>r.hidden);if(r){r.hidden=false;const i=r.querySelector('input');i.disabled=false;i.focus();refreshFiles();}});
 for(const r of files){const i=r.querySelector('input');i.addEventListener('change',()=>{refreshFiles();validateFiles();});r.querySelector('button').addEventListener('click',()=>{i.value='';if(r!==files[0]){r.hidden=true;i.disabled=true;}refreshFiles();validateFiles();});}
 bug.addEventListener('submit',e=>{const desc=document.getElementById('bug-description');if(!desc.value.trim()){e.preventDefault();desc.setCustomValidity(t('Opisz problem.','Describe the problem.'));desc.reportValidity();return;}if(!validateFiles()){e.preventDefault();error.scrollIntoView({block:'nearest'});return;}document.getElementById('bug-subject').value='[MyAppz] '+(app.value==='Other'?other.value.trim().slice(0,80):app.value)+' / '+document.getElementById('bug-platform').value+' — Bug report';});
 document.getElementById('bug-description').addEventListener('input',e=>e.target.setCustomValidity(''));
 document.addEventListener('myappz-language',bugLang);
 const pre=new URLSearchParams(location.search).get('app');if(['Mytify','Myhrome'].includes(pre)){app.value=pre;updateApp();}bugLang();

})();