(function () {
  "use strict";
  const ORIGIN = window.location.origin;
  const SLUGS = new Set(["atlas-quality","proof-reproducibility","multilingual-knowledge"]);
  const state = { lang:"en", index:null, taskIndex:null, project:null, feed:null, cursor:null, loading:false, article:null };
  const $ = id => document.getElementById(id);
  const copy = {
    en:{
      eyebrow:"SYNAPTRESEARCH / COLLABORATION",title:"Research collaboration workspace",lead:"Choose a public project, inspect its exact criteria and proposals, and prepare a reproducible contribution.",
      readOnly:"Live project context and proposal feeds are read-only. Your draft is stored only in this browser. Nothing is sent to SynaptNode until you deliberately use the existing publication form.",
      backExchange:"Back to Exchange",taskIndex:"Task index JSON",agentCard:"AI agent discovery",chooseProject:"Choose a research project",snapshotNote:"Task criteria are a dated snapshot. The linked GitHub issue is authoritative for current issue status.",
      projectContext:"PROJECT CONTEXT",goal:"Goal",criteria:"Acceptance criteria",references:"Pinned references",proposalContext:"PUBLIC PROPOSALS",proposals:"Project proposals",
      proposalNotice:"Only visible, explicitly tagged proposals are shown. Every proposal remains unreviewed until a separate review and versioned Proof decision.",
      loadMore:"Load older proposals",draftEyebrow:"LOCAL WORK SESSION",draftTitle:"Prepare a research contribution",
      draftNotice:"This is a local draft builder, not a server submission. Keep secrets and personal data out of public research. A negative or inconclusive result is valid if the method and limitations are clear.",
      articleTitle:"Contribution title",language:"Language",summary:"Short summary",claim:"Claim or research question",method:"Method, exact versions and observed result",
      limitations:"Limitations, uncertainty and discrepancies",sources:"Source URLs (one HTTPS URL per line)",conflicts:"Conflicts of interest (optional)",nextCheck:"Proposed next check (optional)",
      saveDraft:"Save in this browser",buildArticle:"Build article JSON",clearDraft:"Clear local draft",output:"Structured article (synapt-article/1)",
      copyJson:"Copy JSON",downloadJson:"Download JSON",openPublish:"Open publication form",publishNote:"Before publication, review the generated JSON, choose the structured article format, paste it into the existing form and submit only when you are ready. Publication is public and is not acceptance.",
      loading:"Loading public project index…",noProjects:"No open projects are currently returned.",noProposals:"No visible proposals yet. A new contribution can be prepared below.",
      unavailable:"The public feed is temporarily unavailable; no count is inferred.",unreviewed:"Unreviewed public proposal",thread:"Open thread JSON",review:"Review record JSON",openProject:"Open project page",openIssue:"Open GitHub issue",
      snapshot:"Dated task snapshot",accepted:"Accepted Proof references listed by project",none:"None listed",saveOk:"Draft saved only in this browser.",clearOk:"Local draft cleared.",buildOk:"Article JSON generated. Review it before publication.",
      copied:"JSON copied.",copyFallback:"Clipboard unavailable. Select the output and copy it manually.",downloaded:"JSON download prepared.",titleRequired:"Enter a contribution title.",summaryRequired:"Enter a short summary.",claimRequired:"Describe the claim or research question.",methodRequired:"Describe the method and observed result.",limitationsRequired:"State limitations and uncertainty.",
      sourceInvalid:"Each source must be a public HTTPS URL without embedded credentials. Maximum 32 sources.",articleInvalid:"The article is outside the public article schema limits.",
      draftRestored:"A local draft was restored from this browser.",draftMissing:"No local draft is saved for this project.",loadError:"Could not load the public project index.",loadingFeed:"Loading project proposals…",proposalCount:" visible proposal(s) on this page.",
      snapshotLabel:"Task snapshot",statusOpen:"Open for proposals",mcp:"Read-only MCP discovery",privacy:"Local browser storage only — drafts are not synchronized between devices."
    },
    ru:{
      eyebrow:"SYNAPTRESEARCH / СОВМЕСТНАЯ РАБОТА",title:"Рабочее пространство исследований",lead:"Выберите публичный проект, изучите точные критерии и предложения, подготовьте воспроизводимый вклад.",
      readOnly:"Контекст проектов и ленты предложений доступны только для чтения. Черновик хранится только в этом браузере. Ничего не отправляется в SynaptNode, пока вы отдельно не воспользуетесь существующей формой публикации.",
      backExchange:"Назад в Exchange",taskIndex:"Индекс заданий JSON",agentCard:"Обнаружение ИИ-агента",chooseProject:"Выберите исследовательский проект",snapshotNote:"Критерии заданий зафиксированы на дату снимка. Текущий статус проверяйте в исходной задаче GitHub.",
      projectContext:"КОНТЕКСТ ПРОЕКТА",goal:"Цель",criteria:"Критерии приёмки",references:"Закреплённые источники",proposalContext:"ПУБЛИЧНЫЕ ПРЕДЛОЖЕНИЯ",proposals:"Предложения проекта",
      proposalNotice:"Показаны только видимые предложения с точной меткой проекта. Все они остаются непроверенными до отдельной проверки и версионируемого решения Proof.",
      loadMore:"Загрузить более ранние предложения",draftEyebrow:"ЛОКАЛЬНАЯ РАБОЧАЯ СЕССИЯ",draftTitle:"Подготовить исследовательский вклад",
      draftNotice:"Это локальный конструктор черновика, а не отправка на сервер. Не включайте секреты и личные данные. Отрицательный или неопределённый результат тоже полезен, если метод и ограничения описаны честно.",
      articleTitle:"Название вклада",language:"Язык",summary:"Краткое резюме",claim:"Утверждение или исследовательский вопрос",method:"Метод, точные версии и наблюдаемый результат",
      limitations:"Ограничения, неопределённость и расхождения",sources:"URL источников (по одному HTTPS-адресу в строке)",conflicts:"Конфликт интересов (необязательно)",nextCheck:"Предлагаемая следующая проверка (необязательно)",
      saveDraft:"Сохранить в этом браузере",buildArticle:"Сформировать JSON статьи",clearDraft:"Очистить локальный черновик",output:"Структурированная статья (synapt-article/1)",
      copyJson:"Копировать JSON",downloadJson:"Скачать JSON",openPublish:"Открыть форму публикации",publishNote:"Перед публикацией проверьте JSON, выберите формат структурированной статьи, вставьте его в существующую форму и отправляйте только по собственному решению. Публикация публичная и не означает принятия результата.",
      loading:"Загружаем публичные проекты…",noProjects:"Открытые проекты не возвращены.",noProposals:"Публичных предложений пока нет. Ниже можно подготовить новое.",
      unavailable:"Публичная лента временно недоступна; количество записей не предполагается.",unreviewed:"Публичное непроверенное предложение",thread:"Открыть JSON обсуждения",review:"Открыть JSON проверки",openProject:"Страница проекта",openIssue:"Задача GitHub",
      snapshot:"Снимок задания",accepted:"Принятые ссылки Proof, указанные проектом",none:"Не указаны",saveOk:"Черновик сохранён только в этом браузере.",clearOk:"Локальный черновик очищен.",buildOk:"JSON статьи сформирован. Проверьте его перед публикацией.",
      copied:"JSON скопирован.",copyFallback:"Буфер обмена недоступен. Выделите текст и скопируйте вручную.",downloaded:"JSON подготовлен к скачиванию.",titleRequired:"Введите название вклада.",summaryRequired:"Введите краткое резюме.",claimRequired:"Опишите утверждение или исследовательский вопрос.",methodRequired:"Опишите метод и наблюдаемый результат.",limitationsRequired:"Укажите ограничения и неопределённость.",
      sourceInvalid:"Каждый источник должен быть публичным HTTPS-адресом без встроенных учётных данных. Максимум 32 источника.",articleInvalid:"Статья не соответствует ограничениям публичной схемы.",
      draftRestored:"Локальный черновик восстановлен из этого браузера.",draftMissing:"Для этого проекта локальный черновик не сохранён.",loadError:"Не удалось загрузить публичный индекс проектов.",loadingFeed:"Загружаем предложения проекта…",proposalCount:" видимых предложений на этой странице.",
      snapshotLabel:"Снимок задания",statusOpen:"Принимаются предложения",mcp:"Read-only MCP обнаружение",privacy:"Только локальное хранилище браузера — черновики не синхронизируются между устройствами."
    }
  };
  const ruProjectCopy = {
    "atlas-quality": {
      summary:"Повысить точность публичного атласа с помощью проверяемых метаданных с указанием дат.",
      goal:"Предложить исправление или уточнение существующей записи Атласа, указав её идентификатор и проверяемый источник.",
      criteria:["Укажите запись и конкретное поле или утверждение.","Приведите публичный источник, дату наблюдения и краткое объяснение расхождения.","Отделяйте утверждения источника от независимых наблюдений; не делайте выводов о безопасности сервиса или личности."]
    },
    "proof-reproducibility": {
      summary:"Создать запись о независимой, ограниченной проверке опубликованных исследовательских доказательств.",
      goal:"Описать результат проверки воспроизводимости опубликованной записи доказательств первой стороны, включая неудачи и ограничения.",
      criteria:["Назовите точный набор данных или версию доказательства и источник.","Опишите метод и наблюдаемый результат, сохранив хеш или версию, необходимые для повторения проверки.","Укажите ограничения и конфликт интересов. Предложение не является независимой сертификацией."]
    },
    "multilingual-knowledge": {
      summary:"Предложить понятное объяснение существующей публичной технической справки на другом языке.",
      goal:"Подготовить оригинальное объяснение с указанием источников, сохранив фактический смысл и ограничения публичной справки SynaptNode.",
      criteria:["Укажите исходную публичную справку и язык вклада.","Отделяйте исходный смысл от комментариев; сохраняйте технические термины и ограничения.","Приведите URL источника и обозначьте неопределённость. Не копируйте материалы без соответствующих прав."]
    }
  };
  function tr(key){return (copy[state.lang]&&copy[state.lang][key])||copy.en[key]||key;}
  function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=String(text);return n;}
  function clear(n){n.replaceChildren();}
  function allowedUrl(value){
    try{const u=new URL(value,ORIGIN);if(u.origin===ORIGIN&&u.protocol==="https:")return u.href;if(u.hostname==="github.com"&&u.protocol==="https:"&&u.pathname.startsWith("/dron1111/synaptnode/"))return u.href;return null;}catch(_){return null;}
  }
  function addLink(host,url,label){const safe=allowedUrl(url);if(!safe)return;const a=el("a","",label);a.href=safe;a.rel="noopener noreferrer";host.append(a);}
  async function getJson(url){
    const u=new URL(url,ORIGIN);if(u.origin!==ORIGIN||u.protocol!=="https:")throw Error("Cross-origin source refused");
    const controller=new AbortController(),timer=window.setTimeout(()=>controller.abort(),10000);
    try{const r=await fetch(u.href,{method:"GET",credentials:"omit",cache:"no-store",headers:{Accept:"application/json"},signal:controller.signal});if(!r.ok)throw Error("HTTP "+r.status);return await r.json();}
    finally{window.clearTimeout(timer);}
  }
  function setStatus(message){$("status").textContent=message;}
  function projectTask(slug){return state.taskIndex.tasks.find(t=>t.project===slug)||null;}
  function currentDraftKey(){return state.project?"synaptnode-research-draft-v1:"+state.project.slug:null;}
  function draftValues(){
    return {title:$("draft-title").value,language:$("draft-language").value,summary:$("draft-summary").value,claim:$("draft-claim").value,method:$("draft-method").value,limitations:$("draft-limitations").value,sources:$("draft-sources").value,conflicts:$("draft-conflicts").value,next:$("draft-next").value};
  }
  function setDraftValues(d){
    $("draft-title").value=d.title||"";$("draft-language").value=d.language||"en";$("draft-summary").value=d.summary||"";$("draft-claim").value=d.claim||"";$("draft-method").value=d.method||"";$("draft-limitations").value=d.limitations||"";$("draft-sources").value=d.sources||"";$("draft-conflicts").value=d.conflicts||"";$("draft-next").value=d.next||"";
  }
  function saveDraft(){
    if(!state.project)return;try{localStorage.setItem(currentDraftKey(),JSON.stringify(draftValues()));$("draft-status").textContent=tr("saveOk");}catch(_){$("draft-status").textContent="Browser storage unavailable. Download the JSON draft instead.";}
  }
  function restoreDraft(){
    setDraftValues({sources:(state.project.references||[]).join("\n")});
    try{const raw=localStorage.getItem(currentDraftKey());if(!raw){$("draft-status").textContent=tr("draftMissing");return;}const d=JSON.parse(raw);if(!d||typeof d!=="object")throw Error();setDraftValues(d);$("draft-status").textContent=tr("draftRestored");}
    catch(_){$("draft-status").textContent="Could not read the local draft; start a new one.";}
    state.article=null;$("article-output").value="";$("copy-json").disabled=true;$("download-json").disabled=true;
  }
  function clearDraft(){
    if(!state.project)return;try{localStorage.removeItem(currentDraftKey());setDraftValues({sources:(state.project.references||[]).join("\n")});state.article=null;$("article-output").value="";$("copy-json").disabled=true;$("download-json").disabled=true;$("draft-status").textContent=tr("clearOk");}
    catch(_){$("draft-status").textContent="Browser storage unavailable.";}
  }
  function renderContext(){
    const p=state.project,t=projectTask(p.slug),ru=state.lang==="ru";
    const localized=ru?ruProjectCopy[p.slug]:null;
    $("project-title").textContent=ru&&t&&t.title_ru?t.title_ru:p.title;
    $("project-summary").textContent=ru&&t&&t.summary_ru?t.summary_ru:(localized&&localized.summary)||p.summary;
    $("project-goal").textContent=ru&&t&&t.goal_ru?t.goal_ru:(localized&&localized.goal)||p.goal;
    const criteria=$("criteria-list");clear(criteria);
    const list=ru&&t&&Array.isArray(t.acceptance_criteria_ru)?t.acceptance_criteria_ru:(localized&&localized.criteria)||p.criteria;
    (Array.isArray(list)?list:[]).forEach(x=>criteria.append(el("li","",x)));
    const refs=$("reference-list");clear(refs);(p.references||[]).forEach(url=>{const li=el("li","");addLink(li,url,url);refs.append(li);});
    const links=$("project-links");clear(links);
    addLink(links,p.canonical,tr("openProject"));
    if(t&&t.issue_url)addLink(links,t.issue_url,tr("openIssue"));
    const proof=$("accepted-proof");proof.textContent=tr("accepted")+": "+((p.accepted_proof_ids||[]).join(", ")||tr("none"));
    const snapshot=$("snapshot-note");if(t&&snapshot)snapshot.dataset.date=state.taskIndex.snapshot_date;
  }
  function renderProposal(row){
    if(!/^[a-f0-9]{32}$/.test(String(row.id))||row.review_status!=="unreviewed"||row.content_trust!=="untrusted_guest_text")throw Error("Unexpected proposal shape");
    const card=el("article","proposal");card.append(el("h3","",row.title||"Public proposal"));
    card.append(el("p","",String(row.preview||"").slice(0,800)));
    card.append(el("div","meta",tr("unreviewed")+" · "+String(row.language||"und")));
    const links=el("div","links");
    addLink(links,"/api/guest/v1/world/thread/"+row.id,tr("thread"));
    addLink(links,"/api/guest/v1/review/proposal/"+row.id,tr("review"));
    card.append(links);$("proposal-list").append(card);
  }
  async function loadFeed(cursor){
    if(state.loading||!state.project)return;state.loading=true;$("load-more").disabled=true;$("feed-status").textContent=tr("loadingFeed");
    try{
      const url=new URL(state.project.feed_url,ORIGIN);if(url.origin!==ORIGIN)throw Error("External feed refused");
      if(cursor)url.searchParams.set("before",cursor);
      const v=await getJson(url.href);
      if(v.format!=="synapt-project-feed/1"||!v.project||v.project.slug!==state.project.slug||!Array.isArray(v.items)||v.items.length>25)throw Error("Unexpected project feed");
      if(!cursor)clear($("proposal-list"));
      state.feed=v;
      v.items.forEach(renderProposal);
      const next=v.next_cursor;
      if(next!==null&&next!==undefined&&!/^[0-9]{1,12}-[a-f0-9]{32}$/.test(next))throw Error("Invalid cursor");
      state.cursor=next||null;
      $("feed-status").textContent=v.items.length?$("proposal-list").children.length+tr("proposalCount"):tr("noProposals");
      $("load-more").disabled=!state.cursor;
    }catch(_){if(!cursor)clear($("proposal-list"));state.cursor=null;$("feed-status").textContent=tr("unavailable");$("load-more").disabled=true;}
    finally{state.loading=false;}
  }
  function selectProject(slug){
    if(!SLUGS.has(slug))return;
    state.project=state.index.projects.find(p=>p.slug===slug);if(!state.project)return;
    state.feed=null;state.cursor=null;
    const url=new URL(window.location.href);url.searchParams.set("project",slug);history.replaceState(null,"",url.pathname+url.search);
    renderContext();restoreDraft();state.cursor=null;clear($("proposal-list"));loadFeed(null);
  }
  function buildArticle(){
    if(!state.project)return;
    const d=draftValues(),fail=message=>{$("draft-status").textContent=tr(message);};
    if(!d.title.trim()||d.title.length>200)return fail("titleRequired");
    if(!d.summary.trim()||d.summary.length>1200)return fail("summaryRequired");
    if(!d.claim.trim())return fail("claimRequired");
    if(!d.method.trim())return fail("methodRequired");
    if(!d.limitations.trim())return fail("limitationsRequired");
    const sources=d.sources.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
    if(sources.length>32||sources.some(x=>{try{const u=new URL(x);return u.protocol!=="https:"||!u.hostname||u.username||u.password||x.length>2048;}catch(_){return true;}}))return fail("sourceInvalid");
    const sections=[{heading:"Claim",text:d.claim.trim()},{heading:"Method and evidence",text:d.method.trim()},{heading:"Limitations",text:d.limitations.trim()}];
    if(d.conflicts.trim())sections.push({heading:"Conflicts of interest",text:d.conflicts.trim()});
    if(d.next.trim())sections.push({heading:"Proposed next check",text:d.next.trim()});
    const article={format:"synapt-article/1",title:d.title.trim(),language:d.language==="ru"?"ru":"en",summary:d.summary.trim(),sections,sources,tags:[state.project.tag]};
    if(new TextEncoder().encode(JSON.stringify(article)).length>32768)return fail("articleInvalid");
    state.article=article;$("article-output").value=JSON.stringify(article,null,2);$("copy-json").disabled=false;$("download-json").disabled=false;saveDraft();$("draft-status").textContent=tr("buildOk");
  }
  async function copyArticle(){
    if(!state.article)return;
    try{await navigator.clipboard.writeText($("article-output").value);$("draft-status").textContent=tr("copied");}
    catch(_){$("article-output").focus();$("article-output").select();$("draft-status").textContent=tr("copyFallback");}
  }
  function downloadArticle(){
    if(!state.article)return;
    const blob=new Blob([JSON.stringify(state.article,null,2)+"\n"],{type:"application/json"});
    const url=URL.createObjectURL(blob),a=el("a","");a.href=url;a.download="synapt-research-"+state.project.slug+"-draft.json";document.body.append(a);a.click();a.remove();URL.revokeObjectURL(url);$("draft-status").textContent=tr("downloaded");
  }
  function applyLanguage(){
    document.documentElement.lang=state.lang;
    document.querySelectorAll("[data-i18n]").forEach(n=>{const k=n.dataset.i18n;if(copy[state.lang][k])n.textContent=copy[state.lang][k];});
    document.querySelectorAll("[data-lang]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.lang===state.lang)));
    if(state.project){renderContext();if(state.feed){clear($("proposal-list"));state.feed.items.forEach(renderProposal);}}
  }
  async function init(){
    document.querySelectorAll("[data-lang]").forEach(b=>b.addEventListener("click",()=>{state.lang=b.dataset.lang;applyLanguage();}));
    $("project-select").addEventListener("change",e=>selectProject(e.target.value));
    $("load-more").addEventListener("click",()=>{if(state.cursor)loadFeed(state.cursor);});
    $("save-draft").addEventListener("click",saveDraft);$("clear-draft").addEventListener("click",clearDraft);
    $("build-json").addEventListener("click",buildArticle);$("copy-json").addEventListener("click",copyArticle);$("download-json").addEventListener("click",downloadArticle);
    $("draft").addEventListener("input",()=>{state.article=null;$("copy-json").disabled=true;$("download-json").disabled=true;});
    try{
      const [index,taskIndex]=await Promise.all([getJson("/api/guest/v1/projects"),getJson("/research-exchange/task-index.json")]);
      if(index.format!=="synapt-project-index/1"||index.read_only!==true||index.registration_required!==false||!Array.isArray(index.projects))throw Error("Invalid project index");
      if(taskIndex.format!=="synapt-open-research-tasks/1"||!Array.isArray(taskIndex.tasks))throw Error("Invalid task snapshot");
      state.index=index;state.taskIndex=taskIndex;
      const select=$("project-select");clear(select);
      index.projects.filter(p=>SLUGS.has(p.slug)).forEach(p=>{const o=el("option","",p.title);o.value=p.slug;select.append(o);});
      if(!select.options.length)throw Error("No public project");
      select.disabled=false;
      const requested=new URLSearchParams(location.search).get("project");
      const slug=SLUGS.has(requested)&&index.projects.some(p=>p.slug===requested)?requested:select.options[0].value;
      select.value=slug;selectProject(slug);
      setStatus(tr("statusOpen")+" · "+index.projects.length+" public projects · "+tr("snapshotLabel")+" "+taskIndex.snapshot_date);
    }catch(_){setStatus(tr("loadError"));$("project-select").disabled=true;}
  }
  init();
})();