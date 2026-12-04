
function tell(s){let n=document.getElementById('status');n.textContent=s;n.style.display='block';setTimeout(()=>n.style.display='none',2400)}
function fallback(n){let t=document.createElement('textarea');t.value=n.innerText;t.style.cssText='position:fixed;left:-10000px;top:0';document.body.appendChild(t);t.select();let ok=document.execCommand('copy');t.remove();if(!ok)throw Error('copy failed')}
document.addEventListener('click',async e=>{let b=e.target.closest('button[data-copy]');if(!b)return;let n=document.getElementById(b.dataset.copy);try{if(navigator.clipboard&&window.isSecureContext)await navigator.clipboard.writeText(n.innerText);else fallback(n);tell('コピーしました')}catch(err){try{fallback(n);tell('コピーしました')}catch(e){tell('この欄の文章を選択してコピーしてください')}}});
