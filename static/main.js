
/* Trace & Soul — shared UI for the portable Python app and hosted edition. */
const $=(q,node=document)=>node.querySelector(q);
const $$=(q,node=document)=>[...node.querySelectorAll(q)];
const root=$('#studio'), cloud=!!root.dataset.login;
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=n=>'NT$ '+Number(n).toLocaleString('en-US');
const when=x=>new Date(x).toLocaleString('zh-TW',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
const icons={
 wall:'M4 4h16v16H4z M4 16l5-5 4 4 3-3 4 4 M16 8a1 1 0 1 0 .1 0',
 collab:'M15 20v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2 M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0 M16 4a3.5 3.5 0 0 1 0 7 M17 14q5 1 5 6',
 quote:'M5 2.5h14v19H5z M9 7h6 M9 11h.2m5.6 0h.2 M9 14h.2m5.6 0h.2 M9 17.5h.2m5.6 0h.2',
 commission:'M2 7h20v13H2z M8 7V4h8v3 M2 11q10 5 20 0 M12 12v3',
 inbox:'M3 4h18v13H9l-5 4v-4H3z M7 9h10 M7 12h6',
 mine:'M3 5h7l2 2h9v13H3z M3 10h18',
 profile:'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 21a8 7 0 0 1 16 0',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6',
 plus:'M12 5v14M5 12h14',close:'M5 5l14 14M5 19L19 5',menu:'M3 6h18M3 12h18M3 18h18',
 grid:'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
 list:'M4 5h16M4 12h16M4 19h16',
 sort:'M3 6h18M6 12h12M9 18h6',heart:'M12 21S2 15 2 8a5 5 0 0 1 10-1 5 5 0 0 1 10 1c0 7-10 13-10 13Z',
 star:'M12 2l3.1 6.5 7 1-5 5 1.1 7-6.2-3.4-6.2 3.4 1.1-7-5-5 7-1Z',
 bell:'M4 17q2-3 2-8a6 6 0 0 1 12 0q0 5 2 8H4 M10 20q2 3 4 0 M12 2v1',
 write:'M4 15L16 3l5 5L9 20l-6 1zM13 6l5 5',
 lock:'M5 10h14v11H5z M8 10V7a4 4 0 1 1 8 0v3M12 14v3',
 signout:'M10 4H4v16h6M10 12h11M17 8l4 4-4 4', upload:'M4 15v5h16v-5 M12 15V3 M7 8l5-5 5 5',
 back:'M15 5l-7 7 7 7', chevron:'M9 5l7 7-7 7', refresh:'M20 10a8 8 0 1 0-1 6M20 4v6h-6',
};
const icon=(i,size=20)=>`<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" fill="none"><path d="${icons[i]}"/></svg>`;
const btn=(a,label,ic='',cls='btn',attr='')=>`<button type="button" class="${cls}" data-a="${esc(a)}" ${attr}>${ic?icon(ic):''}${esc(label)}</button>`;
const ib=(a,ic,label,cls='icon')=>btn(a,'',ic,cls,`aria-label="${label}" title="${label}"`);
const inp=(name,label,value='',attr='')=>`<label>${label}<input name="${name}" value="${esc(value)}" ${attr}></label>`;
const area=(name,label,value='',attr='')=>`<label>${label}<textarea name="${name}" rows="4" ${attr}>${esc(value)}</textarea></label>`;
const options=(items,v)=>items.map(x=>{let [k,t]=Array.isArray(x)?x:[x,x];return `<option value="${esc(k)}" ${String(k)===String(v)?'selected':''}>${esc(t)}</option>`}).join('');
const select=(name,label,items,v='')=>`<label>${label}<select name="${name}">${options(items,v)}</select></label>`;
const submit=(label,ic='',cls='btn primary')=>`<button class="${cls}" type="submit">${ic?icon(ic):''}${label}</button>`;
const num='type="number" min="0" max="100000000" step="1"';
const rulesVersion='2026-12-24.1';
const rules=(section='',label='法律與使用規範')=>`<a class="terms-link" target="_blank" rel="noopener" href="/legal#${section}">${label}</a>`;
const dealNote=`<p class="fine">請先約定報酬、修改次數、交期與商用權利。本站不代收款或保證履約。 ${rules('deal','委託交易須知')}</p>`;
const routes={wall:'匿名投稿',collab:'聯名合作',quote:'委託估價',commission:'找委託',mine:'我的創作',inbox:'訊息匣',profile:'個人設定'};
const cats=['插畫','油畫','攝影','平面設計','3D／動態','手作','其他'];
const works=['頭像／大頭貼','半身角色立繪','全身角色立繪','場景／氛圍插畫','書籍／專輯封面'];
const prices=[1200,2500,4000,5000,6500];
let user=null,route='',seq=0,chatId=null,afterLogin=null,view='grid',todos=[],photoUrl;
const fresh=()=>({q:'',category:'',sort:'new',tab:'',offset:0,status:'',style:'',min_budget:'',max_budget:''});
let f=fresh();
root.innerHTML=`<aside></aside><button type="button" class="shade" data-a="nav-close" aria-label="收合選單"></button>
<div id="body"><header></header><main></main></div><dialog aria-labelledby="dlgtitle"></dialog><div id="toast" role="status"></div>`;
const dlg=$('dialog'),main=$('main'),header=$('header');
let timer;
function toast(s){clearTimeout(timer);$('#toast').textContent=s;$('#toast').classList.add('show');timer=setTimeout(()=>$('#toast').classList.remove('show'),3200)}
function error(e){let msg=e.message||'操作失敗，請稍後再試。';if(dlg.open){$('.err',dlg).textContent=msg;$('.err',dlg).scrollIntoView({block:'nearest'})}else toast(msg)}
let sessionVersion=0;
const sessions=typeof BroadcastChannel==='function'?new BroadcastChannel('trace-account'):null;
function clearAccount(){
 sessionVersion++;seq++;user=null;todos=[];afterLogin=null;inviteProject='';f=fresh();
 close();dlg.replaceChildren();main.replaceChildren();chromeUI();
}
sessions?.addEventListener('message',()=>{clearAccount();location.reload()});
window.addEventListener('pagehide',()=>{if(user)clearAccount()});
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
async function api(path,method='GET',body){
 const version=sessionVersion;
 const opts={method,headers:{'X-Requested-With':'TraceSoul'},cache:'no-store'};
 if(body instanceof FormData)opts.body=body;
 else if(method!=='GET'){opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(body||{})}
 let res;try{res=await fetch('/api/'+path,opts)}catch{throw Error('連線中斷，請檢查網路或確認主程式仍在執行。')}
 const data=await res.json().catch(()=>null);
 if(version!==sessionVersion)throw Error('帳號狀態已變更，請重新操作。');
 if(!res.ok){if(res.status===401&&user){clearAccount();render()}throw Error(typeof data?.detail==='string'?data.detail:'無法完成操作，請重新整理。')}
 if(res.status===200&&data===null&&path!=='me')throw Error('登入可能已過期，請重新整理頁面。');
 return data;
}
const query=o=>new URLSearchParams(Object.entries(o).filter(([,v])=>v!==''&&v!=null)).toString();
function go(target){close();if(route===target){f=fresh();render()}else location.hash=target}
const nav=k=>`<a href="#${k}" ${route===k?'aria-current="page"':''}>${icon(k,21)}${routes[k]}${k==='inbox'?'<b class="unread"></b>':''}</a>`;
function chromeUI(){
 $('aside').innerHTML=`<a href="#wall" class="brand"><img src="/static/mark.svg" alt=""><div>TRACE <i>&amp;</i> SOUL<small>痕跡與靈魂</small></div></a>
 <nav><h3>探索</h3>${['wall','collab','quote','commission'].map(nav).join('')}
 <hr><h3>個人空間</h3>${['mine','inbox','profile'].map(nav).join('')}</nav>
 <div class="foot">${rules()}${user?btn('tickets','我的申請與申訴','','quiet'):''}${user?.is_admin?btn('review','管理員審核','','quiet'):''}${user?btn('logout','登出','signout','quiet'):''}<small>© TRACE & SOUL</small></div>`;
 header.innerHTML=`${ib('nav','menu','開啟選單','icon mobile')}
 <div class="crumb">${icon(route,19)} ${routes[route]}</div>
 <div class="h-actions">${user?`${ib('inbox','bell','查看訊息','icon inboxicon')}<button type="button" data-a="profile" class="person"><b class="avatar">${esc(Array.from(user.name)[0])}</b><span>${esc(user.name)}</span></button>`:cloud?btn('login','登入','profile','btn outline'):btn('login','登入','','quiet')+btn('register','註冊','','btn outline')}</div>`;
 badges();
}
function badges(){
 const n=todos.reduce((s,x)=>s+x.unread,0);
 $$('.unread').forEach(b=>b.textContent=n||'');$('.inboxicon')?.classList.toggle('marked',n>0);
}
function close(){if(dlg.open)dlg.close();chatId=null;document.body.classList.remove('navopen');if(photoUrl){URL.revokeObjectURL(photoUrl);photoUrl=null}}
function modal(title,html,width=''){
 chatId=null;dlg.className=width;
 dlg.innerHTML=`<div class="dlg-head"><h2 id="dlgtitle">${esc(title)}</h2>${ib('close','close','關閉')}</div><div class="dlg-body">${html}<p class="err" role="alert"></p></div>`;
 if(!dlg.open)dlg.showModal();dlg.scrollTop=0;
}
dlg.addEventListener('cancel',()=>{chatId=null});
const auth=fn=>user?fn():login(false,fn);
const showPass = '<label class="check" style="display:flex;flex-direction:row;gap:7px;font-weight:400"><input type="checkbox" data-reveal>顯示密碼</label>';
function recovery(email, sent=false){
 const address=inp('email','註冊信箱',email,'type="email" autocomplete="email" maxlength="254" required');
 const pw='type="password" autocomplete="new-password" minlength="8" maxlength="128" required';
 modal(sent?'重設密碼':'忘記密碼',`<form id="${sent?'reset-password':'forgot-password'}" class="stack">
 ${sent?`<p class="fine">若信箱已註冊，請查收最新的 10 位數驗證碼，10 分鐘內有效。也請檢查垃圾郵件。</p>
 ${address}
 ${inp('code','驗證碼','','type="text" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{10}" maxlength="10" required')}
 ${inp('password','新密碼','','placeholder="至少 8 個字元" '+pw)}
 ${inp('confirm','再次輸入新密碼','',pw)}
 ${showPass}${submit('更新密碼')}
 ${btn('forgot','沒收到？60 秒後可重新申請','','textbtn')}`:
 `<p class="fine">請填寫註冊時使用的信箱。我們會透過 Brevo 寄送一次性驗證碼。重設後，所有裝置都需重新登入。</p>
 ${address}${submit('寄送驗證碼')}${btn('enter-code','已經有驗證碼','','textbtn')}`}
 ${btn('login','返回登入','','textbtn')}</form>`,'small');
}
function login(reg=false,fn=null){
 if(cloud){window.open(root.dataset.login,'_top');return}
 afterLogin=fn;
 modal(reg?'建立帳號':'會員登入',`<form id="${reg?'register':'login'}" class="stack">
 ${reg?inp('name','公開暱稱','','required maxlength="40" placeholder="合作與接案時顯示，匿名投稿時隱藏"'):''}
 ${inp('email','電子信箱','','required maxlength="254" type="email" autocomplete="email"')}
 ${inp('password','密碼','',`type="password" required minlength="8" maxlength="128" autocomplete="${reg?'new-password':'current-password'}" placeholder="至少 8 個字元"`)}
 <div class="row spread">${showPass}${reg?'':btn('forgot','忘記密碼？','','textbtn')}</div>
 ${reg?'<p class="fine">預設不加入創作者名錄。你可以在個人設定中公開專長，接收合作邀請。</p>':''}
 ${reg?`<div class="fine">註冊前請閱讀 ${rules('terms','服務條款')}、${rules('rules','社群規範')} 和 ${rules('privacy','隱私權政策')}。信箱用於帳號及聯繫，資料由美國與愛爾蘭的服務處理。</div><label class="check consent"><input required type="checkbox" name="terms" value="${rulesVersion}"><span>我同意服務條款及社群規範，並已閱讀隱私權政策。</span></label>`:''}
 ${submit(reg?'註冊並登入':'登入')}${btn('toggle-auth',reg?'已有帳號？登入':'第一次來？建立帳號','','textbtn')}</form>`,'small');
}
function ticketForm(id='',appeal=false){
 const kinds=appeal?['下架申訴']:id?['著作權侵害','冒用身分','騷擾或不當內容','疑似詐騙','其他違規']:['個資權利申請','刪除帳號申請','其他問題'];
 modal(appeal?'下架申訴':id?'檢舉作品':'提出申請',`<form id="ticket" class="stack" data-id="${id}">
 <p>${id?'作品 #'+esc(id)+'　':'申請由管理員人工處理，送出後不會立即刪除帳號。'}${rules(id?'report':'privacy',id?'正式侵權通知與回復方式':'個資權利')}</p>
 ${select('kind','事項',kinds)}
 ${area('body','說明與相關線索','','required minlength="5" maxlength="1500" placeholder="請提供事件經過、作品來源或申請事項，勿附密碼、身分證號等敏感資料。"')}
 <p class="fine">內容供管理員審核，會記錄你的會員編號。站內檢舉不取代正式法律通知。</p>
 ${submit('送出申請')}</form>`);
}
async function cases(admin){
 const data=await api(admin?'review':'tickets');
 const rows=admin?data:data.sent;
 const hidden=admin?'':data.hidden.map(p=>`<section><h3>已下架 · ${esc(p.title)}</h3><p class="prose">${esc(p.reply)}</p>${btn('appeal:'+p.post_id,'提出申訴')}</section>`).join('');
 modal(admin?'管理員審核':'我的申請與申訴',`<div class="stack cases">
 ${admin?'<p class="fine">檢舉說明僅供審核。正式通知、轉送和個資請求需另行依法處理。</p>':btn('request','個資、刪除帳號及其他申請','','btn primary')}
 ${hidden}${!rows.length&&!hidden?'<p>目前沒有案件。</p>':''}
 ${rows.map(t=>`<section><small>${esc(new Date(t.created*1000).toLocaleDateString('zh-TW'))} · ${esc(t.ticket)}</small>
 <h3>${esc(t.kind)} · ${esc(t.state)}</h3>
 ${t.post_id?'<div>作品 #'+t.post_id+'</div>':''}
 ${admin?`<small>申請人 #${t.sender} ${t.author?'· 投稿者 #'+t.author:''}</small><p class="prose">${esc(t.body)}</p>`:''}
 ${t.reply?`<p class="prose">處理回覆　${esc(t.reply)}</p>`:''}
 ${admin?`<div class="row">${t.title?btn('post:'+t.post_id,'查看作品'):''}
 ${btn('handle:'+t.ticket+':'+(t.title?(t.hidden?'hidden':'visible'):'none'),'審核回覆','','btn primary')}</div>`:''}</section>`).join('')}
 ${rules('report','檢舉及回復說明')}</div>`,'wide');
}
function handleCase(id,mode){
 const choices=mode==='none'?['處理中','結案']:mode==='hidden'?['處理中','恢復','結案']:['處理中','下架','結案'];
 modal('審核回覆',`<form id="decision" data-id="${id}" class="stack">
 ${select('action','處理方式',choices)}
 ${area('note','理由或回覆','','required maxlength="600"')}
 <p class="fine">回覆供申請人查看，下架理由也會顯示給作者。請勿透露檢舉人資料。結案只更新紀錄，不能代替資料刪除或寄送法定通知。</p>
 ${submit('確認送出')}</form>`);
}
function requirePage(){return `<div class="empty">${icon('lock',42)}<h2>登入後查看${routes[route]}</h2>${btn('login','登入會員','profile','btn primary')}</div>`}
function profile(){
 return `<h1>個人設定</h1><div class="row">會員編號 #${user.id} ${btn('tickets','個資與刪除帳號申請','','textbtn')}</div><form id="profile" class="stack form-panel"><div class="row"><b class="avatar big">${esc(Array.from(user.name)[0])}</b><div><strong>${esc(user.email)}</strong><p class="fine">${cloud?'使用 ChatGPT 帳號登入':'僅本人可查看信箱'}</p></div></div>
 ${inp('name','公開暱稱',user.name,'required maxlength="40"')}${inp('skills','創作專長',user.skills,'maxlength="200" placeholder="如水彩、繪本、書籍裝幀"')}
 ${area('bio','關於我',user.bio,'maxlength="600"')}
 <label class="check"><input name="discoverable" type="checkbox" ${user.discoverable?'checked':''}>加入創作者名錄，接收合作邀請</label>
 <p class="fine">名錄會顯示暱稱、專長與簡介。發起企劃或委託時會顯示暱稱。匿名投稿與留言只顯示該篇的代號。</p>
 <hr><h2 id="prices">我的報價標準</h2><p class="fine">以新臺幣設定各類作品的基礎價格，供自己在委託估價時使用。</p><div class="cols">${works.map((w,i)=>inp('rate'+i,w,user.rates[i],'type="number" required min="100" max="10000000"')).join('')}</div>
 <div class="row">${submit('儲存設定')}${btn('logout','登出','signout','quiet')}</div></form>`;
}
function hero(title,desc,label,action,kicker){
 return `<section class="hero"><div class="kicker">${kicker}</div><h1>${title}</h1><p>${desc}</p>${btn(action,label,'plus','btn primary')}</section>`;
}
function empty(title,desc='',action='',label=''){
 return `<div class="empty"><img src="/static/easel.png" alt=""><h3>${title}</h3><p>${desc}</p>${action?btn(action,label,'','textbtn'):''}</div>`;
}
function tabs(items,current,key='tab',cls='tabs'){
 return `<div class="${cls}">${items.map(([k,v])=>btn(`filter:${key}:${k}`,v,'','',`aria-pressed="${current===k}"`)).join('')}</div>`;
}
function search(ph,more=''){
 return `<form id="search" class="search"><div class="searchbox">${icon('search',19)}<input name="q" type="search" value="${esc(f.q)}" maxlength="200" aria-label="搜尋" placeholder="${ph}">${f.q?ib('clear','close','清除搜尋'):''}</div>${more}${more?submit('搜尋','','btn outline'):''}</form>`;
}
const pager=length=>`<div class="pager">${f.offset?btn('prev','上一頁'):''}${length===60?btn('next','下一頁'):''}</div>`;


/* Anonymous gallery */
function postCard(p){
 return `<article class="art"><button class="art-link" data-a="post:${p.id}">
 ${p.image?`<img loading="lazy" src="${esc(p.image)}" alt="${esc(p.title)}">`:`<div class="paper">${esc(p.content)}</div>`}
 <div><small>${esc(p.category)} · ${esc(p.method||'未標示')} · ${when(p.created_at)}</small><h3>${esc(p.title)}</h3><div class="tags">${p.tags.map(t=>`<span>#${esc(t)}</span>`).join('')}</div></div></button>
 <div class="row fine">${btn('like:'+p.id,p.likes,'heart',`quiet ${p.liked?'liked':''}`,`aria-label="按讚 ${p.likes}" aria-pressed="${p.liked}"`)}${btn('post:'+p.id,p.comments,'inbox','quiet','aria-label="查看留言"')}<span class="row">${icon('star',17)}${p.ratings?p.rating:'—'}</span></div></article>`;
}
async function gallery(mine=false){
 const {category,sort,q,offset}=f;
 const rows=await api('posts?'+query({q,category,sort,offset,mine}));
 return (mine?'':hero('匿名作品牆','放下署名，分享作品與創作中的疑問。','匿名投稿','newpost','Member Gallery'))+
 `<div class="bar"><h2>${mine?'我的投稿':'探索作品'}</h2><div class="tools">${search('搜尋作品或標籤')}
 <div class="sort">${icon('sort',17)}<select aria-label="作品排序" id="sort">${options([['new','最新發布'],['popular','熱門作品']],sort)}</select></div><div class="views">${ib('grid','grid','格狀檢視','icon '+(view==='grid'?'selected':''))}${ib('list','list','清單檢視','icon '+(view==='list'?'selected':''))}</div></div></div>
 ${tabs([['','全部'],...cats.map(x=>[x,x])],category,'category','categories')}
 ${rows.length?`<div class="works ${view}">${rows.map(postCard).join('')}</div>`:q||category||offset?empty('沒有符合的作品','試試其他關鍵字或分類。','clear','清除篩選'):empty(mine?'你還沒有投稿':'還沒有投稿',mine?'發布後，就能在這裡管理作品。':'上傳作品，邀請大家分享看法。','newpost','發布第一件作品')}
 ${pager(rows.length)}`;
}
function editPost(p={}){
 modal(p.id?'編輯作品':'匿名投稿',`<form id="postform" data-id="${p.id||''}" class="stack">
 <div class="note">${icon('lock',18)}<span>作品僅限登入會員查看，每篇都有獨立的匿名代號。請留意畫面中的簽名與個人資訊。</span></div>
 <label class="upload"><input type="file" accept="image/png,image/webp,image/jpeg" name="image"><img alt="作品預覽" ${p.image?`src="${esc(p.image)}"`:'hidden'}><span>${icon('upload')} ${p.image?'更換圖片':'選擇作品圖片'}<small>JPG、PNG 或 WebP，最多 8 MB</small></span></label>
 ${p.image?'<label class="check"><input type="checkbox" name="remove_image">移除原始圖片</label>':''}
 <label>創作方式<select required name="method">${options([['','請選擇創作方式'],'手繪','數位繪圖','攝影','AI 輔助創作','AI 生成作品','混合媒材','其他'],p.method||'')}</select></label>
 <div class="cols">${inp('title','作品標題',p.title,'required maxlength="100"')}${select('category','作品分類',cats,p.category)}</div>
 ${area('content','作品說明',p.content,'maxlength="3000" placeholder="分享創作理念，或說說你想聽哪方面的建議。圖片與說明至少填寫一項。"')}
 ${inp('tags','標籤',p.tags?.join('，'),'placeholder="如 光影、海岸、構圖，最多 8 個"')}
 <div class="fine">${rules('rights','作品權利與展示授權')}　投稿不移轉著作權。</div>
 <label class="check consent"><input type="checkbox" required name="rights" value="${rulesVersion}"><span>我有權投稿並授權平台在展示期間，為會員瀏覽而儲存、轉檔及公開傳輸本作品。</span></label>
 ${submit(p.id?'儲存變更':'匿名發布')}</form>`);
}
async function preparePhoto(fd){
 const file=fd.get('image');
 if(!file?.size){fd.delete('image');return}
 if(file.size>8*1024**2)throw Error('圖片請選擇 8 MB 以內的檔案。');
 fd.delete('remove_image');
 if(!cloud)return;
 const bitmap=await createImageBitmap(file).catch(()=>null);
 if(!bitmap)throw Error('無法讀取圖片，請使用 JPG、PNG 或 WebP。');
 const {width:w,height:h}=bitmap;
 if(w*h>20000000){bitmap.close();throw Error('請將圖片縮小至 2,000 萬像素以內。')}
 const c=document.createElement('canvas'),factor=Math.min(1,2400/Math.max(w,h));
 c.width=Math.max(1,Math.round(w*factor));c.height=Math.max(1,Math.round(h*factor));
 const ctx=c.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(bitmap,0,0,c.width,c.height);bitmap.close();
 const jpeg=await new Promise(done=>c.toBlob(done,'image/jpeg',0.92));
 if(!jpeg||jpeg.size>8*1024**2)throw Error('轉換圖片失敗，請選用較小的檔案。');
 fd.set('image',jpeg,'art.jpg');
}
async function post(id,scroll=false){
 const p=await api('posts/'+id);
 modal(p.title,`<div class="row spread"><span class="fine">${esc(p.alias)}　·　${when(p.created_at)}</span>
 ${p.mine?`<div class="row">${btn('editpost:'+id,'編輯','write','quiet')}${btn('deletepost:'+id,'刪除','','danger')}</div>`:''}</div>
 ${p.image?`<a href="${esc(p.image)}" target="_blank" rel="noopener"><img class="full-art" alt="${esc(p.title)}" src="${esc(p.image)}"></a>`:''}
 <div class="row spread"><small>作品 #${p.id}　·　${esc(p.method||'未標示')}</small>${p.mine?'':btn('report:'+p.id,'檢舉作品','','textbtn')}</div>
 <p class="prose">${esc(p.content)}</p><p class="fine">會員限定瀏覽。未經授權請勿轉載。 ${rules('rights','著作權說明')}</p><div class="tags"><strong>${esc(p.category)}</strong>${p.tags.map(t=>`<span>#${esc(t)}</span>`).join('')}</div>
 <div class="row spread actions">${btn('react:'+id,p.likes+' 個讚','heart','btn '+(p.liked?'liked':''))}
 <span class="row fine">${p.ratings?p.rating+'／5（'+p.ratings+' 人）':'尚無評分'} ${p.mine?'':`<span class="stars">${[1,2,3,4,5].map(n=>ib(`star:${id}:${n}`,'star',`評 ${n} 星`,n<=p.my_rating?'on':'')).join('')}</span>`}</span></div>
 <hr><h3>匿名討論 · ${p.comments}</h3>${p.discussion.map(c=>`<div class="comment"><div class="row spread"><small>${esc(c.alias)}${c.is_author?' · 作者':''}　${when(c.created_at)}</small>${c.mine?btn(`delcomment:${id}:${c.id}`,'刪除','','danger'):''}</div><div class="prose">${esc(c.content)}</div></div>`).join('')}
 ${user?`<form class="reply" id="comment" data-id="${id}"><input name="content" aria-label="匿名留言" placeholder="留下你的想法…" maxlength="800" required>${submit('留言')}</form>`:btn('login','登入後留言','profile')}`,'wide');
 if(scroll)dlg.scrollTop=dlg.scrollHeight;
}
/* A transparent calculator. Integer operations avoid binary rounding on rate changes. */
const sizeLabels=['社群尺寸（約 1500 px）','A4 印刷（300 dpi）','A3 以上海報'],complexLabels=['簡約','標準','精緻','高度複雜'],useLabels=['非商用','輕商用','全商用'];
const extras=[['額外表情差分',500],['精緻背景',1800],['增加一位角色',1500],['交付 PSD 原始檔',1000]];
function estimator(){
 return `<h1>委託估價</h1><p class="sub">選擇作品規格，即時試算委託預算。正式報價與授權範圍由雙方約定。</p>${dealNote}
 <div class="calculator"><form class="stack form-panel" id="estimate">
 ${select('type','作品類型',works.map((w,i)=>[i,w]))}
 ${select('size','尺寸與解析度',sizeLabels.map((s,i)=>[i,s+' ×'+[1,1.25,1.5][i]]))}
 ${select('complexity','畫面複雜度',complexLabels.map((s,i)=>[i,s+' ×'+[0.85,1,1.35,1.7][i]]),1)}
 ${select('usage','使用範圍',useLabels.map((s,i)=>[i,s+' ×'+[1,1.5,2.2][i]]))}
 <fieldset><legend>加購項目</legend>${extras.map(([name,fee],i)=>`<label class="check"><input type="checkbox" name="extra" value="${i}">${name} <small>+ ${money(fee)}</small></label>`).join('')}</fieldset>
 <label class="check"><input name="rush" type="checkbox">急件處理（7 日內交稿，總額加收 30%）</label></form>
 <div><div class="bill"><div class="kicker">Estimate</div><div id="breakdown" aria-live="polite"></div>
 ${btn('usequote','帶入委託需求','plus','btn primary')}${btn('rates','設定我的底價','quote','quiet')}</div></div></div>`;
}
function calc(){
 let el=$('#estimate');if(!el)return;
 let fd=new FormData(el),d=Object.fromEntries(fd);
 const base=(user?.rates||prices)[d.type],s=[100,125,150][d.size],c=[85,100,135,170][d.complexity],u=[100,150,220][d.usage];
 const add=fd.getAll('extra').map(x=>extras[x]),a=add.reduce((sum,x)=>sum+x[1],0);
 const adj=Math.floor(base*s*c/10000),license=Math.floor(adj*u/100)-adj;
 const rush=d.rush?Math.floor((adj+license+a)*30/100):0,total=adj+license+a+rush;
 const details=[[user?'我的底價':'參考底價',base],['尺寸與複雜度調整',adj-base],['授權加價',license],...add,['急件費',rush]];
 $('#breakdown').innerHTML=`<h2>${money(total)}</h2><p>參考區間 ${money(Math.floor(total*90/10000)*100)} ～ ${money(Math.floor(total*115/10000)*100)}</p><hr>
 ${details.map(([k,v])=>`<div class="amount"><span>${k}</span><b>${money(v)}</b></div>`).join('')}<hr><small>區間依總額的 90% 至 115% 計算，無條件捨去至百元。此為試算，並非市場行情。</small>`;
 return {kind:'commission',title:works[d.type]+'委託',style:works[d.type],budget:total,terms:useLabels[d.usage]+(d.rush?'，7 日內交稿':''),description:[works[d.type],sizeLabels[d.size],complexLabels[d.complexity],...add.map(x=>x[0])].join('、')};
}


/* Collaboration and commission listings */
const active=p=>p.status==='open'||(p.kind==='collab'&&p.status==='active');
const appStatus={pending:'待回覆',accepted:'已接受',rejected:'已婉拒',withdrawn:'已撤回'};
const titleFor=k=>k==='collab'?'聯名企劃':'委託需求';
const other=a=>a.owner_id===user.id?a.applicant_name:a.owner_name;
const stageTag=p=>`<span class="status ${p.status==='open'?'open':''}">${esc(p.stage)}</span>`;
async function listings(kind,mine=false){
 const co=kind==='collab',creators=co&&f.tab==='creators', {q,style,min_budget,max_budget,status,offset}=f;
 let html=mine?'':co?hero('聯名合作','尋找不同領域的創作者，一起完成新企劃。','發布企劃','newcollab','Collaboration'):hero('找委託','從風格、預算與交期，找出適合你的案件。','發布委託','newcommission','Commissions');
 if(!mine&&co)html+=tabs([['','合作企劃'],['creators','創作者名錄']],f.tab);
 if(creators){
  const rows=await api('creators?'+query({q,offset}));
  return html+`<div class="bar">${search('暱稱、創作領域或專長')}${btn('profile','我要加入名錄','profile','quiet')}</div>
  <div class="cards">${rows.map(c=>`<article class="panel"><div class="row"><b class="avatar">${esc(Array.from(c.name)[0])}</b><h3>${esc(c.name)}</h3></div><p>${esc(c.skills)}</p><p class="prose">${esc(c.bio)}</p>${btn('invite:'+c.id,'邀請合作','collab','btn outline')}</article>`).join('')}</div>`+
  (rows.length?'':empty(q?'找不到符合的創作者':'尚無其他創作者加入','你可以在個人設定公開專長，讓其他人找到你。','profile','編輯個人設定'))+pager(rows.length);
 }
 const rows=await api('projects?'+query({kind,mine,q,style,min_budget,max_budget,status}));
 html+=`<div class="bar project-search">${search(co?'搜尋企劃、技能或暱稱':'搜尋委託或暱稱',co?'':`<input aria-label="風格" name="style" placeholder="風格" value="${esc(style)}" maxlength="120">
 <input aria-label="最低預算" name="min_budget" ${num} placeholder="最低預算" value="${esc(min_budget)}">
 <input aria-label="最高預算" name="max_budget" ${num} placeholder="最高預算" value="${esc(max_budget)}">`)}</div>
 <div class="row spread">${tabs([['','全部'],['open',co?'招募中':'待接案'],['active','進行中'],['completed','已完成'],['closed','已關閉']],status,'status','categories')}${q||style||min_budget||max_budget?btn('clear','清除篩選','close','quiet'):''}</div>`;
 return html+(rows.length?`<div class="cards">${rows.map(p=>`<button class="panel project-card" data-a="project:${p.id}">
 <div class="row spread">${stageTag(p)}<small>${p.mine?'我的發布':esc(p.owner_name)}</small></div>
 <h3>${esc(p.title)}</h3><div class="desc">${esc(p.description)}</div>
 <div class="fine">${esc(p.style)}</div><hr><div class="row spread"><strong>${p.budget?money(p.budget):'報酬另議'}</strong><small>${p.deadline?'預計 '+esc(p.deadline):p.application_count+' 筆申請與邀請'}</small></div></button>`).join('')}</div>`:
 q||style||min_budget||max_budget||status?empty('找不到符合的項目','請調整搜尋條件。','clear','清除篩選'):empty('目前沒有'+titleFor(kind),co?'說說你的想法，以及期待的合作方式。':'列出需要的作品、預算和交件日期。','new'+kind,'發布'+titleFor(kind)));
}
function projectForm(p={},invitee=''){
 const co=p.kind==='collab';
 modal((p.id?'編輯':'發布')+titleFor(p.kind),`<form id="projectform" class="stack" data-kind="${p.kind}" data-id="${p.id||''}" data-invitee="${invitee}">${dealNote}
 ${inp('title','標題',p.title,`required maxlength="80" placeholder="${co?'例如　獨立刊物插畫聯名':'例如　水彩風格專輯封面'}"`)}
 ${inp('style',co?'徵求專長':'風格與類型',p.style,'required maxlength="120"')}
 ${area('description',co?'企劃內容':'委託內容',p.description,'maxlength="3000" required')}
 ${area('terms',co?'合作條件與分工':'使用範圍與交付規格',p.terms,'maxlength="1000"')}
 <div class="cols">${inp('budget',co?'預算 NT$（0 為另議）':'預算 NT$',p.budget??(co?0:''),co?num:'type="number" min="1" max="100000000" required')}${inp('deadline','預計交付日（選填）',p.deadline,'type="date"')}</div>
 <small>將公開顯示暱稱「${esc(user.name)}」。請勿在內容中填寫私人聯絡資訊。</small>
 ${submit(p.id?'儲存變更':invitee?'先發布企劃，再填邀請':'確認發布')}</form>`);
}
function applicationRow(a){
 return `<button class="thread" data-a="chat:${a.id}"><div><strong>${esc(other(a))}</strong><small>${a.direction==='invite'?'合作邀請':'申請'} · ${appStatus[a.status]}${a.quote?' · '+money(a.quote):''}</small><div class="ellipsis">${esc(a.last_message)}</div></div>${a.unread?`<b class="unread">${a.unread}</b>`:icon('chevron')}</button>`;
}
async function project(id){
 const p=await api('projects/'+id),co=p.kind==='collab',a=p.my_application;
 const canUpdate=p.status==='active'&&(p.mine||a?.status==='accepted');
 let actions='';
 if(p.mine){
  if(co&&active(p))actions+=btn('findcreators:'+id,'邀請創作者','collab','btn primary');
  if(p.status==='open')actions+=btn('editproject:'+id,'編輯','write')+btn('end:'+id,'關閉招募','','danger');
 }else if(active(p)&&(!a||['withdrawn','rejected'].includes(a.status)))actions+=btn('apply:'+id,co?'申請合作':'申請接案','write','btn primary');
 const stages=['草圖','線稿','上色','完稿','已結案'],choices=stages.slice(stages.indexOf(p.stage)+1,p.mine?5:4);
 modal(p.title,`<div class="row spread">${stageTag(p)}<small>${esc(p.owner_name)}　·　${when(p.created_at)}</small></div>
 <h3>${p.budget?money(p.budget):'報酬另議'}</h3>
 <p>${esc(p.style)}　·　${p.deadline?'預計 '+esc(p.deadline)+' 交付':'交付日另議'}</p>
 <p class="prose">${esc(p.description)}</p>
 ${p.terms?`<h3>${co?'合作與分工':'用途及規格'}</h3><p class="prose">${esc(p.terms)}</p>`:''}
 <div class="row actions">${actions}</div>
 ${p.history?.length?`<hr><h3>進度追蹤 · ${p.progress}%</h3><progress value="${p.progress}" max="100"></progress>
 <div class="history">${p.history.map(h=>`<small>${when(h.created_at)}　${esc(h.stage)} ${h.progress}%</small>`).join('')}</div>`:''}
 ${canUpdate&&(co?p.mine||p.progress<99:choices.length)?`<form id="progress" class="reply" data-id="${id}">${co?inp('progress',p.mine?'進度（100% 代表結案）':'進度百分比',Math.min(p.mine?100:99,p.progress+10),`type="number" min="${p.progress+1}" max="${p.mine?100:99}" required`):select('stage','下一階段',choices)}${submit('更新進度')}</form>`:''}
 ${p.applications?.length?`<hr><h3>申請與私訊</h3>${p.applications.map(applicationRow).join('')}`:p.mine?'<small>尚未收到申請。</small>':''}`);
}
async function invite(uid,pid=''){
 const available=(await api('projects?kind=collab&mine=true')).filter(active);
 if(!available.length)return projectForm({kind:'collab'},uid);
 modal('邀請聯名合作',`<form id="invite" data-id="${uid}" class="stack">${select('project_id','選擇合作企劃',available.map(p=>[p.id,p.title]),pid)}
 ${area('message','邀請內容','','required maxlength="1500" placeholder="介紹企劃與想邀請對方負責的部分…"')}${submit('送出邀請')}</form>`);
}
async function applyTo(id){
 const p=await api('projects/'+id);
 modal(p.kind==='collab'?'申請合作':'申請接案',`<form id="apply" class="stack" data-id="${id}">${dealNote}<h3>${esc(p.title)}</h3>
 ${area('message','自我介紹與提案','','required maxlength="1500" placeholder="說明相關經驗、創作方式與可配合的時間。"')}
 ${inp('quote','報價 NT$（0 為另議）',0,num)}<small>只有案件雙方可以看到提案、報價與後續私訊。對方會看到你的暱稱。</small>${submit('送出申請')}</form>`);
}
async function inbox(){
 todos=await api('inbox');badges();
 return `<div class="row spread"><h1>訊息匣</h1>${btn('refresh','重新整理','refresh','quiet')}</div>
 ${tabs([['','全部'],['pending','待回覆'],['accepted','已接受']],f.tab)}
 <div class="threads">${todos.filter(a=>!f.tab||a.status===f.tab).map(a=>`<div class="conversation"><div class="row spread"><b>${esc(a.project_title)}</b><small>${when(a.updated_at)}</small></div>${applicationRow(a)}</div>`).join('')||empty('這裡暫時沒有訊息','送出申請或收到邀請後，就能在這裡討論細節。','collab','探索聯名企劃')}</div>`;
}
const bubbles=(rows)=>rows.map(m=>`<div class="bubble ${user.id===m.sender_id?'self':''}"><small>${esc(m.sender_name)} · ${when(m.created_at)}</small><p class="prose">${esc(m.body)}</p></div>`).join('');
async function chat(id){
 todos=await api('inbox');
 const a=todos.find(t=>t.id===+id);if(!a)throw Error('找不到這筆申請。');
 const rows=await api(`applications/${id}/messages`),canChat=['pending','accepted'].includes(a.status)&&!['closed','completed'].includes(a.project_status);
 modal('與 '+other(a)+' 的對話',`<button class="thread" data-a="project:${a.project_id}"><div><strong>${esc(a.project_title)}</strong><small>${esc(a.stage)} · ${a.progress}%　查看案件進度</small></div>${icon('chevron')}</button>
 <div class="proposal"><strong>${a.direction==='invite'?'合作邀請':'接案／合作申請'} · ${appStatus[a.status]}</strong><p class="prose">${esc(a.message)}</p>
 ${a.quote?`<small>申請報價 ${money(a.quote)}</small>`:''}
 <div class="row">${a.can_decide?btn('decide:'+id+':accept','接受','','btn primary')+btn('decide:'+id+':reject','婉拒'):a.can_withdraw?btn('decide:'+id+':withdraw','撤回','','danger'):''}</div></div>
 <div class="messages">${bubbles(rows)}</div>
 ${canChat?`<form class="reply" id="send" data-id="${id}"><input name="body" maxlength="2000" required aria-label="私訊" placeholder="輸入私訊…">${submit('傳送')}</form>`:'<small>這段對話已結束，仍可查看紀錄。</small>'}`);
 chatId=id;const messages=$('.messages');messages.scrollTop=messages.scrollHeight;
 if(a.unread){await api(`applications/${id}/read`,'POST');a.unread=0}
 badges();if(route==='inbox')await render(true);
}


/* Page state, navigation and forms */
let inviteProject='';
async function render(keep=false){
 const n=++seq;
 if(!keep){chromeUI();window.scrollTo(0,0);main.innerHTML='<p class="loading">載入中…</p>'}
 let html='';
 try{
  if(!user&&route==='wall'){
   html=hero('匿名作品牆','作品與留言僅限會員瀏覽。登入後，看看大家的創作，也分享你的靈感。','登入看作品','login','Member Gallery')
     +'<div class="row" style="justify-content:center;margin:26px 0;flex-wrap:wrap"><span class="sub">第一次來到這裡？</span>'+btn('register','建立帳號','','textbtn')+'</div><p style="text-align:center" class="fine">'+rules()+'</p>';
  }
  else if(!user&&['mine','profile','inbox'].includes(route))html=requirePage();
  else if(route==='wall')html=await gallery();
  else if(route==='collab'||route==='commission')html=await listings(route);
  else if(route==='quote')html=estimator();
  else if(route==='profile')html=profile();
  else if(route==='inbox')html=await inbox();
  else if(route==='mine')html='<h1>我的創作</h1>'+tabs([['','匿名投稿'],['collab','聯名企劃'],['commission','委託需求']],f.tab)+(f.tab?await listings(f.tab,true):await gallery(true));
 }catch(e){html=`<div class="empty"><p>${esc(e.message)}</p>${btn('refresh','再試一次','refresh')}</div>`}
 if(n!==seq)return;
 main.innerHTML=html;calc();
}
function routeChange(){
 const key=location.hash.slice(1);
 close();f=fresh();route=Object.hasOwn(routes,key)?key:'wall';
 if(route!=='collab')inviteProject='';
 document.title=routes[route]+'｜TRACE & SOUL';
 render();
}
function confirmation(prompt,action){
 modal('確認操作',`<p>${esc(prompt)}</p><div class="row actions">${btn('close','取消')}${btn('confirm','確認','','btn primary')}</div>`,'small');
 $('[data-a=confirm]').onclick=async e=>{e.currentTarget.disabled=true;try{await action()}catch(err){error(err);$('[data-a=confirm]')?.removeAttribute('disabled')}};
}
async function click(key){
 const [action,id,opt]=key.split(':');
 switch(action){
  case 'report':return ticketForm(id);
  case 'appeal':return ticketForm(id,true);
  case 'request':return ticketForm();
  case 'tickets':return cases(false);
  case 'review':return cases(true);
  case 'handle':return handleCase(id,opt);
  case 'nav':document.body.classList.add('navopen');break;
  case 'nav-close':case 'close':close();break;
  case 'refresh':return render();
  case 'login':return login(false,dlg.open?()=>render():null);
  case 'register':return login(true);
  case 'forgot':case 'enter-code':return recovery($('[name=email]',dlg)?.value||'',action==='enter-code');
  case 'toggle-auth':return login(!!$('#login'),afterLogin);
  case 'logout':
   if(cloud){window.open(root.dataset.logout,'_top');return}
   await api('logout','POST');clearAccount();sessions?.postMessage('logout');go('wall');toast('已登出');break;
  case 'profile':case 'inbox':case 'collab':return go(action);
  case 'rates':return auth(()=>go('profile'));
  case 'filter':
   if(id==='tab'){f=fresh();inviteProject=''}
   f[id]=opt;f.offset=0;return render(true);
  case 'clear':f={...fresh(),tab:f.tab};return render(true);
  case 'grid':case 'list':view=action;return render(true);
  case 'prev':case 'next':f.offset+=action==='prev'?-60:60;return render();
  case 'newpost':return auth(()=>editPost());
  case 'post':return post(id);
  case 'editpost':return editPost(await api('posts/'+id));
  case 'deletepost':return confirmation('刪除後無法還原作品與討論紀錄。確定刪除？',async()=>{
   await api('posts/'+id,'DELETE');close();await render(true);toast('已刪除投稿')});
  case 'like':case 'star':case 'react':case 'delcomment':
   return auth(async()=>{
    if(action==='star')await api(`posts/${id}/rating`,'PUT',{score:+opt});
    else if(action==='delcomment')await api(`posts/${id}/comments/${opt}`,'DELETE');
    else await api(`posts/${id}/like`,'POST');
    if(action!=='like')await post(id,true);
    return render(true);
   });
  case 'newcollab':case 'newcommission':return auth(()=>projectForm({kind:action.slice(3)}));
  case 'usequote':{
   const draft=calc();return auth(()=>projectForm(draft));
  }
  case 'project':return project(id);
  case 'editproject':return projectForm(await api('projects/'+id));
  case 'end':return confirmation('關閉後不再接受申請，未回覆的邀請與申請會一併結束。',async()=>{
   await api(`projects/${id}/progress`,'POST',{status:'closed'});close();await render();toast('已關閉招募');
  });
  case 'apply':return auth(()=>applyTo(id));
  case 'findcreators':close();inviteProject=id;route='collab';history.replaceState(null,'','#collab');f={...fresh(),tab:'creators'};return render();
  case 'invite':return auth(()=>invite(id,inviteProject));
  case 'chat':return chat(id);
  case 'decide':return confirmation(opt==='accept'?'接受後將建立合作關係。委託案件只會選定一位接案人，確認接受？':opt==='reject'?'確定婉拒這次提案？':'確定撤回此次申請或邀請？',async()=>{
   await api(`applications/${id}/decision`,'POST',{action:opt});await chat(id);await render(true);
  });
 }
}
async function save(form){
 const fd=new FormData(form),data=Object.fromEntries(fd),id=form.dataset.id;
 switch(form.id){
  case 'forgot-password':
   await api(form.id,'POST',data);
   if(form.isConnected&&dlg.open)recovery(data.email,true);
   return;
  case 'reset-password':
   if(data.password!==data.confirm)throw Error('兩次輸入的密碼不一致。');
   delete data.confirm;
   await api(form.id,'POST',data);
   login(false);$('[name=email]',dlg).value=data.email;
   $('#login').insertAdjacentHTML('afterbegin','<p role="status">密碼已更新，請用新密碼登入。</p>');
   return;
  case 'ticket':
   if(id)data.post_id=Number(id);
   await api('tickets','POST',data);await cases(false);toast('已送出，請在我的申請查看進度。');break;
  case 'decision':
   await api('review/'+id,'POST',data);await cases(true);await render(true);toast('已記錄審核結果');break;
  case 'search':Object.assign(f,data,{offset:0});return render(true);
  case 'login':case 'register':{
   user=await api(form.id,'POST',data);sessions?.postMessage('login');close();chromeUI();const cb=afterLogin;afterLogin=null;
   await render(true);await syncInbox();toast('歡迎，'+user.name);
   if(cb)await cb();break
  }
  case 'profile':{
   const {name,skills,bio}=data;
   user=await api('me','PATCH',{name,skills,bio,discoverable:!!data.discoverable,rates:works.map((_,i)=>+data['rate'+i])});
   chromeUI();toast('已儲存個人設定與底價');break
  }
  case 'postform':{
   await preparePhoto(fd);
   const p=await api(id?'posts/'+id:'posts',id?'PATCH':'POST',fd);
   close();f=fresh();await render();await post(p.id);toast(id?'已更新作品':'已匿名發布');break
  }
  case 'comment':await api(`posts/${id}/comments`,'POST',data);await post(id,true);await render(true);break;
  case 'projectform':{
   data.budget=+data.budget;if(!id)data.kind=form.dataset.kind;
   const p=await api(id?'projects/'+id:'projects',id?'PATCH':'POST',data);
   close();f=fresh();if(route==='mine')f.tab=p.kind;
   if(route==='quote'){route='commission';history.replaceState(null,'','#commission')}
   await render();toast(id?'已更新內容':'已發布'+titleFor(p.kind));
   if(form.dataset.invitee)await invite(form.dataset.invitee,p.id);else await project(p.id);
   break
  }
  case 'apply':case 'invite':{
   const incoming=form.id==='invite';
   const body=incoming?{applicant_id:+id,message:data.message}:{message:data.message,quote:+data.quote};
   const a=await api(`projects/${incoming?data.project_id:id}/${form.id}`,'POST',body);
   await render(true);await chat(a.id);toast('已送出'+(incoming?'邀請':'申請'));break
  }
  case 'progress':{
   if('progress' in data)data.progress=+data.progress;
   const update=async()=>{await api(`projects/${id}/progress`,'POST',data);await project(id);await render(true);toast('已更新進度')};
   if(data.progress===100||data.stage==='已結案')confirmation('結案後無法再修改進度或傳送新訊息。確認完成？',update);
   else await update();break
  }
  case 'send':
   await api(`applications/${id}/messages`,'POST',data);await chat(id);$('#send input')?.focus();break;
 }
}
root.addEventListener('submit',async e=>{
 e.preventDefault();const form=e.target,b=$('button[type=submit]',form);
 if(form.dataset.busy)return;
 if(b)b.disabled=true;form.dataset.busy='yes';if(dlg.open)$('.err',dlg).textContent='';
 try{await save(form)}catch(err){error(err)}finally{if(b)b.disabled=false;delete form.dataset.busy}
});
root.addEventListener('click',async e=>{
 if(e.target===dlg&&e.clientX!==0){const r=dlg.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close()}
 if(e.target.closest('aside a')){close();if(e.target.closest('aside a').hash===location.hash)routeChange()}
 const button=e.target.closest('[data-a]');if(!button||button.disabled)return;
 button.disabled=true;
 try{await click(button.dataset.a)}catch(err){error(err)}finally{button.disabled=false}
});
root.addEventListener('change',e=>{
 const t=e.target;
 if(t.matches('[data-reveal]')){
   for(const el of $$('input[name=password],input[name=confirm]',t.form))el.type=t.checked?'text':'password';
   return;
 }
 if(t.id==='sort'){f.sort=t.value;f.offset=0;render(true)}
 if(t.type==='file'&&t.files[0]){
   if(photoUrl)URL.revokeObjectURL(photoUrl);
   if(t.files[0].size>8*1024**2){t.value='';return error(Error('請選擇 8 MB 以內的圖片。'))}
   photoUrl=URL.createObjectURL(t.files[0]);let img=$('.upload img');img.src=photoUrl;img.hidden=false;
   if($('[name=remove_image]'))$('[name=remove_image]').checked=false;
 }
 if(t.name==='remove_image'&&t.checked){$('.upload img').hidden=true;$('.upload input').value=''}
});
let searchTimer;
root.addEventListener('input',e=>{
 if(e.target.closest('#estimate'))calc();
 if(e.target.name==='q'&&$('#search input')===e.target){
  const input=e.target;clearTimeout(searchTimer);
  searchTimer=setTimeout(async()=>{
   if(!input.isConnected||document.activeElement!==input)return;
   const pos=input.selectionStart;await save(input.form);
   const el=$('#search input');if(el&&!dlg.open){el.focus({preventScroll:true});el.setSelectionRange(pos,pos)}
  },480)
 }
});
async function syncInbox(){
 if(!user||document.hidden)return;
 const who=user.id,prev=JSON.stringify(todos);
 const rows=await api('inbox');if(who!==user?.id)return;
 todos=rows;badges();
 if(prev===JSON.stringify(rows))return;
 if(route==='inbox'&&!dlg.open)await render(true);
 if(chatId&&dlg.open){
  const id=chatId,thread=rows.find(x=>x.id===+id);
  if(!thread?.unread)return;
  const draft=$('#send input')?.value||'';
  if(draft){toast('有新回覆，送出草稿後會更新對話。');return}
  await chat(id);
 }
}
window.addEventListener('hashchange',routeChange);
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.body.classList.remove('navopen')});
async function boot(){
 try{user=await api('me')}catch(e){error(e)}
 routeChange();syncInbox().catch(()=>{});
 setInterval(()=>syncInbox().catch(()=>{}),12000)
}
boot();

