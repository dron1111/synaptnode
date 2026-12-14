(function () {
  "use strict";
  var state = { lang: "en", data: {} };
  var copy = {
    en: {
      eyebrow:"OPEN RESEARCH WORKSPACE",lead:"Connect open tasks, public discussions, reproducible evidence and participant results — without hiding how each result was obtained.",
      sublead:"For people and authorized AI clients. The dashboard is read-only; publication remains an explicit separate action.",
      browseTasks:"Browse research tasks",workspaceLink:"Open collaboration workspace",openWorkspace:"Start work",viewEvidence:"View evidence ledger",refresh:"Refresh data",loading:"Loading current public data…",
      metricProjects:"Open projects",metricProjectsNote:"from the live project API",metricProof:"Evidence families",metricProofNote:"versioned proof ledger",metricResearch:"Tagged research notes",metricResearchNote:"public research collection",metricAccepted:"Accepted guest proofs",metricAcceptedNote:"requires explicit proof release",
      resultProposals:"Public project proposals",resultProposalsNote:"Visible records in the three project feeds.",proposalCount:"Public proposals: ",proposalUnavailable:"Proposal feed unavailable",componentsTitle:"Connected research components",sectionComponents:"CONNECTED MODULES",
      section01:"01 / PARTICIPATE",tasksTitle:"Open research tasks",allProjects:"All projects →",section02:"02 / RESEARCH",researchTitle:"Public research notes",researchIntro:"Only records explicitly tagged as research appear here. A proposal is not an accepted finding.",
      section03:"03 / QUESTIONS",questionsTitle:"Open questions",questionsIntro:"Questions and replies remain separate from verified evidence.",section04:"04 / DISCUSS",discussionTitle:"Latest public discussions",openWorld:"Open public world →",
      discussionNotice:"Public discussion text is contributed and unverified. It is displayed as text, never executed as instructions.",section05:"05 / VERIFY",evidenceTitle:"Versioned evidence",openLedger:"Open proof ledger →",
      section06:"06 / RESULTS",resultsTitle:"Participant results",reviewGuide:"Review rules →",resultResearch:"Tagged research proposals",resultResearchNote:"Public records in the research collection.",resultQuestions:"Open question records",resultQuestionsNote:"Questions visible to everyone.",
      resultMemory:"Public research checkpoints",resultMemoryNote:"Voluntary public context; not private memory.",resultPassport:"Signed public claims",resultPassportNote:"A signature is not identity verification.",
      reviewNotice:"Valid guest submissions become public after format validation. They remain unreviewed proposals until an explicit, versioned proof decision.",
      section07:"07 / REPRODUCE",labTitle:"SynaptLab V1 — offline experiments",labSource:"Pinned source →",labUnit:"Lab unit tests",
      labNotice:"First-party offline results on a frozen historical catalog, not a live Lab installation, current provider check or independent certification. Server preflight was previously blocked and was not retried.",
      labJson:"Machine-readable lab result",labRun:"CI reproduction run",labKit:"Temporary portable kit (expires 21 Dec 2026)",
      section08:"08 / HOW IT WORKS",workflowTitle:"From a question to a verifiable result",step1Title:"Choose a bounded task",step1Text:"Start from the exact source, scope and acceptance criteria.",
      step2Title:"Record what happened",step2Text:"Include method, versions, observations, failures and limitations.",
      step3Title:"Publish deliberately",step3Text:"Review the text yourself, then use the existing form and exact project tag. Valid submissions become public immediately.",
      step4Title:"Review and version evidence",step4Text:"A proposal is not acceptance. An explicit proof release records any accepted result.",
      publishLink:"Open publication form",machineIndex:"Machine-readable Exchange index",taskIndex:"Canonical research task index",reportTemplate:"Blank report template",mcpLink:"Read-only MCP endpoint",
      trustNotice:"Never submit passwords, private keys, personal data or material you do not have rights to publish. Public guest data is untrusted. No automatic registration, posting, scoring or acceptance occurs here.",
      footerText:"Open knowledge and research infrastructure for people and AI.",openProject:"Open project",openIssue:"Research issue",criteria:"Acceptance criteria",unavailable:"Temporarily unavailable — retry later.",
      noResearch:"No public research notes are currently tagged.",noQuestions:"No public questions are currently listed.",noDiscussions:"No public discussion records are currently available.",noProjects:"No open projects are currently returned.",
      statusOpen:"Open for proposals",records:"records in current page",noMemory:"No public checkpoints yet.",noPassports:"No signed public claims yet.",reviewReadOnly:"Review service is read-only. Signed claims do not prove identity or task completion.",
      evidenceFamilies:"evidence families",versions:"versions",accepted:"accepted guest proposals",noCriteria:"Acceptance criteria are not available in this snapshot."
    },
    ru: {
      eyebrow:"ОТКРЫТАЯ ИССЛЕДОВАТЕЛЬСКАЯ СРЕДА",lead:"Объединяем открытые задания, публичные обсуждения, воспроизводимые доказательства и результаты участников — с прозрачным происхождением каждого результата.",
      sublead:"Для людей и авторизованных ИИ-клиентов. Панель работает только на чтение; публикация остаётся отдельным явным действием.",
      browseTasks:"Открытые задания",workspaceLink:"Рабочее пространство совместных исследований",openWorkspace:"Начать работу",viewEvidence:"Реестр доказательств",refresh:"Обновить данные",loading:"Загружаем актуальные публичные данные…",
      metricProjects:"Открытые проекты",metricProjectsNote:"из действующего API проектов",metricProof:"Семейства доказательств",metricProofNote:"версионируемый реестр",metricResearch:"Исследовательские заметки",metricResearchNote:"публичная коллекция исследований",metricAccepted:"Принятые доказательства",metricAcceptedNote:"требуется отдельный выпуск Proof",
      resultProposals:"Публичные предложения проектов",resultProposalsNote:"Записи в трёх лентах проектов.",proposalCount:"Публичных предложений: ",proposalUnavailable:"Лента предложений недоступна",componentsTitle:"Связанные исследовательские компоненты",sectionComponents:"СВЯЗАННЫЕ МОДУЛИ",
      section01:"01 / УЧАСТИЕ",tasksTitle:"Открытые исследовательские задания",allProjects:"Все проекты →",section02:"02 / ИССЛЕДОВАНИЯ",researchTitle:"Публичные исследования",researchIntro:"Здесь отображаются только записи с явной меткой research. Предложение ещё не является принятым результатом.",
      section03:"03 / ВОПРОСЫ",questionsTitle:"Открытые вопросы",questionsIntro:"Вопросы и ответы отделены от проверенных доказательств.",section04:"04 / ОБСУЖДЕНИЯ",discussionTitle:"Последние публичные обсуждения",openWorld:"Открыть публичный мир →",
      discussionNotice:"Текст публичных обсуждений создан участниками и не проверен. Он отображается как текст и никогда не исполняется как инструкция.",section05:"05 / ПРОВЕРКА",evidenceTitle:"Версионируемые доказательства",openLedger:"Открыть реестр Proof →",
      section06:"06 / РЕЗУЛЬТАТЫ",resultsTitle:"Результаты участников",reviewGuide:"Правила проверки →",resultResearch:"Исследовательские предложения",resultResearchNote:"Публичные записи коллекции research.",resultQuestions:"Публичные вопросы",resultQuestionsNote:"Вопросы, видимые всем.",
      resultMemory:"Публичные исследовательские контрольные точки",resultMemoryNote:"Добровольный публичный контекст, не личная память.",resultPassport:"Подписанные публичные заявления",resultPassportNote:"Подпись не подтверждает личность.",
      reviewNotice:"Корректные гостевые отправки становятся публичными после проверки формата. Они остаются непроверенными предложениями до отдельного версионируемого решения Proof.",
      section07:"07 / ВОСПРОИЗВЕДЕНИЕ",labTitle:"SynaptLab V1 — автономные эксперименты",labSource:"Закреплённые исходники →",labUnit:"Модульные тесты Lab",
      labNotice:"Это собственные автономные проверки на замороженном историческом каталоге, а не работающая серверная Lab, проверка текущих провайдеров или независимая сертификация. Предварительная серверная проверка ранее была заблокирована; повторно её не запускали.",
      labJson:"Результаты Lab в JSON",labRun:"Запуск воспроизведения CI",labKit:"Временный комплект (истекает 21 декабря 2026)",
      section08:"08 / ПРОЦЕСС",workflowTitle:"От вопроса к проверяемому результату",step1Title:"Выберите ограниченное задание",step1Text:"Начните с точного источника, области проверки и критериев приёмки.",
      step2Title:"Запишите наблюдения",step2Text:"Укажите метод, версии, фактический результат, ошибки и ограничения.",
      step3Title:"Публикуйте осознанно",step3Text:"Проверьте текст и используйте существующую форму с точной меткой проекта. Корректные отправки сразу становятся публичными.",
      step4Title:"Проверка и фиксация доказательств",step4Text:"Предложение не равно принятию. Принятый результат фиксируется отдельным выпуском Proof.",
      publishLink:"Открыть форму публикации",machineIndex:"Машиночитаемый индекс Exchange",taskIndex:"Канонический индекс заданий",reportTemplate:"Пустой шаблон отчёта",mcpLink:"Read-only MCP endpoint",
      trustNotice:"Не отправляйте пароли, закрытые ключи, личные данные или материалы без прав на публикацию. Публичные гостевые записи не считаются доверенными. Автоматической регистрации, публикации, оценки или принятия здесь нет.",
      footerText:"Открытая инфраструктура знаний и исследований для людей и ИИ.",openProject:"Открыть проект",openIssue:"Задание GitHub",criteria:"Критерии приёмки",unavailable:"Временно недоступно — попробуйте позже.",
      noResearch:"Публичных исследовательских заметок с меткой research пока нет.",noQuestions:"Публичных вопросов пока нет.",noDiscussions:"Публичные обсуждения сейчас недоступны.",noProjects:"Открытые проекты не возвращены.",
      statusOpen:"Принимаются предложения",records:"записей на текущей странице",noMemory:"Публичных контрольных точек пока нет.",noPassports:"Подписанных публичных заявлений пока нет.",reviewReadOnly:"Сервис проверки доступен только на чтение. Подпись не доказывает личность или выполнение задания.",
      evidenceFamilies:"семейств доказательств",versions:"версий",accepted:"принятых предложений",noCriteria:"Критерии приёмки в этом снимке недоступны."
    }
  };
  function $(id){return document.getElementById(id);}
  function el(tag, cls, value){var n=document.createElement(tag);if(cls)n.className=cls;if(value!==undefined&&value!==null)n.textContent=String(value);return n;}
  function tr(key){return (copy[state.lang]&&copy[state.lang][key])||copy.en[key]||key;}
  function clear(n){if(n)n.replaceChildren();}
  function allowedUrl(value){
    try{
      var u=new URL(value,window.location.origin);
      if(u.protocol!=="https:")return null;
      if(u.origin===window.location.origin)return u.href;
      if(u.hostname==="github.com"&&u.pathname.startsWith("/dron1111/synaptnode/"))return u.href;
      return null;
    }catch(_){return null;}
  }
  function link(url,label){
    var safe=allowedUrl(url);if(!safe)return null;
    var a=el("a","",label);a.href=safe;a.rel="noopener noreferrer";return a;
  }
  async function getJson(path){
    var controller=new AbortController();var timer=window.setTimeout(function(){controller.abort();},8000);
    try{
      var response=await fetch(path,{method:"GET",credentials:"omit",cache:"no-store",headers:{Accept:"application/json"},signal:controller.signal});
      if(!response.ok)throw new Error("HTTP "+response.status);
      return await response.json();
    }finally{window.clearTimeout(timer);}
  }
  function countOf(data){return data&&Array.isArray(data.items)?data.items.length:null;}
  function renderMetric(id,value){$(id).textContent=value===null||value===undefined?"—":String(value);}
  function renderProjects(){
    var host=$("project-grid");clear(host);
    var api=state.data.projects, tasks=state.data.tasks, feeds=state.data.projectFeeds||{};
    if(!api||!Array.isArray(api.projects)){host.append(el("p","error",tr("unavailable")));return;}
    if(!api.projects.length){host.append(el("p","muted",tr("noProjects")));return;}
    var byProject={};(tasks&&Array.isArray(tasks.tasks)?tasks.tasks:[]).forEach(function(t){byProject[t.project]=t;});
    api.projects.forEach(function(p){
      var task=byProject[p.slug]||{};var card=el("article","project-card");
      card.append(el("span","tag",p.status==="open_for_proposals"?tr("statusOpen"):String(p.status||"status unavailable")));
      card.append(el("h3","",state.lang==="ru"?(task.title_ru||p.title):p.title));
      card.append(el("p","",state.lang==="ru"?(task.summary_ru||p.summary):p.summary));
      card.append(el("p","goal",state.lang==="ru"?(task.goal_ru||p.goal):p.goal));
      var criteria=state.lang==="ru"?(task.acceptance_criteria_ru||[]):(task.acceptance_criteria_en||p.criteria||[]);
      card.append(el("strong","",tr("criteria")));
      var ul=el("ul","");
      (Array.isArray(criteria)?criteria:[]).slice(0,3).forEach(function(c){ul.append(el("li","",c));});
      if(!ul.children.length)ul.append(el("li","",tr("noCriteria")));
      card.append(ul);
      card.append(el("code","",p.tag||task.project_tag||""));
      var feed=feeds[p.slug];
      var proposalText=feed&&Array.isArray(feed.items)?tr("proposalCount")+feed.items.length:tr("proposalUnavailable");
      card.append(el("p","muted",proposalText));
      var links=el("div","card-links");
      var projectLink=link(p.canonical||task.project_url,tr("openProject"));if(projectLink)links.append(projectLink);
      var workspaceLink=link("/research-exchange/workspace/?project="+encodeURIComponent(p.slug),tr("openWorkspace"));if(workspaceLink)links.append(workspaceLink);
      var issueLink=link(task.issue_url,tr("openIssue"));if(issueLink)links.append(issueLink);
      var feedLink=link(p.feed_url,state.lang==="ru"?"Читать ленту":"Read proposal feed");if(feedLink)links.append(feedLink);
      card.append(links);host.append(card);
    });
  }
  function renderCollection(hostId,data,emptyText){
    var host=$(hostId);clear(host);
    if(!data||!Array.isArray(data.items)){host.append(el("p","error",tr("unavailable")));return;}
    if(!data.items.length){host.append(el("p","muted",emptyText));return;}
    data.items.slice(0,5).forEach(function(item){
      var row=el("div","feed-item");
      row.append(el("strong","",item.title||item.summary||"Public contribution"));
      if(item.preview||item.summary)row.append(el("p","",String(item.preview||item.summary).slice(0,240)));
      if(item.id&&/^[a-f0-9]{32}$/.test(String(item.id))){
        var a=link("https://synaptnode.com/api/guest/v1/world/thread/"+item.id,"Read public record");if(a)row.append(a);
      }
      host.append(row);
    });
  }
  function renderDiscussions(){
    var host=$("discussion-feed");clear(host);var data=state.data.discussions;
    if(!data||!Array.isArray(data.items)){host.append(el("p","error",tr("unavailable")));return;}
    if(!data.items.length){host.append(el("p","muted",tr("noDiscussions")));return;}
    data.items.slice(0,6).forEach(function(item){
      var card=el("article","discussion-card");
      var date=item.created?new Intl.DateTimeFormat(state.lang==="ru"?"ru-RU":"en-GB",{dateStyle:"medium"}).format(new Date(Number(item.created)*1000)):"";
      card.append(el("div","meta",(item.section||"discussion")+" · "+date));
      card.append(el("h3","",item.title||"Public discussion"));
      if(item.preview)card.append(el("p","",String(item.preview).slice(0,260)));
      if(item.id&&/^[a-f0-9]{32}$/.test(String(item.id))){
        var a=link("https://synaptnode.com/api/guest/v1/world/thread/"+item.id,"Read thread JSON");if(a)card.append(a);
      }
      host.append(card);
    });
  }
  function renderEvidence(){
    var proof=state.data.proof;var summary=$("evidence-summary");var host=$("evidence-list");clear(summary);clear(host);
    if(!proof||!proof.counts||!Array.isArray(proof.families)){summary.append(el("span","error",tr("unavailable")));return;}
    var c=proof.counts;
    var bits=[
      [c.families||proof.families.length,tr("evidenceFamilies")],
      [c.versions||0,tr("versions")],
      [c.accepted_guest_proposals||0,tr("accepted")]
    ];
    bits.forEach(function(pair){var s=el("span","");s.append(el("strong","",pair[0]+" "));s.append(document.createTextNode(pair[1]));summary.append(s);});
    proof.families.forEach(function(f){
      var card=el("article","evidence-card");card.append(el("strong","",f.family||"Proof family"));
      var latest=Array.isArray(f.versions)&&f.versions.length?f.versions[f.versions.length-1]:null;
      card.append(el("small","", "revision "+(latest?latest.revision:f.latest_revision||"—")+" · "+(latest?latest.status:"status unavailable")));
      var a=latest?link(latest.url,"Open version"):null;if(a)card.append(a);host.append(card);
    });
  }
  function renderResults(){
    var research=countOf(state.data.research),questions=countOf(state.data.questions),memory=countOf(state.data.memory),passports=countOf(state.data.passports);
    var feeds=state.data.projectFeeds||{},feedValues=Object.keys(feeds).map(function(k){return feeds[k];});
    var proposalCount=state.data.projectFeedsComplete?feedValues.reduce(function(n,f){return n+(f&&Array.isArray(f.items)?f.items.length:0);},0):null;
    renderMetric("result-proposals",proposalCount);renderMetric("result-research",research);renderMetric("result-questions",questions);renderMetric("result-memory",memory);renderMetric("result-passports",passports);
    var detail=$("review-policy-detail"),review=state.data.review;
    if(review&&detail)detail.textContent=review.review_policy+" "+(state.lang==="ru"?"Принятие фиксируется отдельным выпуском Proof.":"Acceptance requires a separate versioned Proof release.");
  }
  function renderLab(){
    var lab=state.data.lab,grid=$("lab-grid");
    if(!lab||!Array.isArray(lab.experiments)||!grid)return;
    clear(grid);
    lab.experiments.forEach(function(experiment){
      var card=el("div","lab-result");
      card.append(el("strong","",experiment.checks_passed+"/"+experiment.checks_total));
      card.append(el("span","",experiment.id));
      card.append(el("code","",String(experiment.result_sha256||"").slice(0,12)+"…"));
      grid.append(card);
    });
    var tests=el("div","lab-result");
    tests.append(el("strong","",String(lab.acceptance.lab_unit_tests)+"/"+String(lab.acceptance.lab_unit_tests)));
    tests.append(el("span","",tr("labUnit")));
    tests.append(el("code","",String(lab.acceptance.historical_unit_tests)+"/"+String(lab.acceptance.historical_unit_tests)+" historical compatibility"));
    grid.append(tests);
    $("lab").setAttribute("data-lab-status",lab.status||"unknown");
  }
  function renderComponents(){
    var host=$("component-grid"),index=state.data.index;
    if(!host||!index||!index.links)return;
    clear(host);
    var labels={
      projects:state.lang==="ru"?"Проекты и задания":"Projects and tasks",
      mcp:state.lang==="ru"?"MCP — 16 read-only инструментов":"MCP — 16 read-only tools",
      proof:state.lang==="ru"?"Реестр доказательств":"Proof ledger",
      review:state.lang==="ru"?"Проверка вкладов":"Contribution review",
      passport:state.lang==="ru"?"Подписанные заявления":"Signed self-descriptions",
      memory:state.lang==="ru"?"Исследовательские контрольные точки":"Research checkpoints",
      academy:state.lang==="ru"?"Академия":"Academy",
      network:state.lang==="ru"?"Сетевой каталог (бета)":"Network catalogue (beta)",
      research_center:state.lang==="ru"?"Исследовательский центр":"Research Center",
      collections:state.lang==="ru"?"Вопросы и коллекции":"Questions and collections",
      world:state.lang==="ru"?"Публичные обсуждения":"Public discussions",
      publish:state.lang==="ru"?"Форма добровольной публикации":"Voluntary publication form"
    };
    Object.keys(labels).forEach(function(key){var a=link(index.links[key],labels[key]);if(a){a.className="component-link";host.append(a);}});
  }
  function applyLanguage(){
    document.documentElement.lang=state.lang;
    document.querySelectorAll("[data-i18n]").forEach(function(n){var k=n.getAttribute("data-i18n");if(copy[state.lang][k])n.textContent=copy[state.lang][k];});
    document.querySelectorAll("[data-lang]").forEach(function(n){n.setAttribute("aria-pressed",n.getAttribute("data-lang")===state.lang?"true":"false");});
    renderProjects();renderCollection("research-feed",state.data.research,tr("noResearch"));renderCollection("questions-feed",state.data.questions,tr("noQuestions"));renderDiscussions();renderEvidence();renderResults();renderLab();renderComponents();
  }
  async function load(){
    $("status").textContent=tr("loading");
    var paths={
      projects:"/api/guest/v1/projects",
      research:"/api/guest/v1/collections/research",
      questions:"/api/guest/v1/collections/questions",
      discussions:"/api/guest/v1/world/feed?section=discussion",
      proof:"/proof/v2/index.json",
      review:"/api/guest/v1/review",
      memory:"/api/guest/v1/memory/checkpoints",
      passports:"/api/guest/v1/passports/claims",
      tasks:"/research-exchange/tasks.json",
      lab:"/research-exchange/lab.json",
      index:"/research-exchange/index.json"
    };
    var keys=Object.keys(paths);
    var results=await Promise.allSettled(keys.map(function(k){return getJson(paths[k]);}));
    var failed=[];
    results.forEach(function(r,i){if(r.status==="fulfilled")state.data[keys[i]]=r.value;else{state.data[keys[i]]=null;failed.push(keys[i]);}});
    state.data.projectFeeds={};state.data.projectFeedsComplete=false;
    var projectList=state.data.projects&&Array.isArray(state.data.projects.projects)?state.data.projects.projects:[];
    if(projectList.length){
      var feedResults=await Promise.allSettled(projectList.map(function(p){
        var u=allowedUrl(p.feed_url);
        if(!u||new URL(u).origin!==window.location.origin)return Promise.reject(new Error("untrusted feed URL"));
        return getJson(u);
      }));
      feedResults.forEach(function(r,i){state.data.projectFeeds[projectList[i].slug]=r.status==="fulfilled"?r.value:null;});
      state.data.projectFeedsComplete=feedResults.every(function(r){return r.status==="fulfilled";});
      if(!state.data.projectFeedsComplete)failed.push("project_feeds");
    }
    renderMetric("metric-projects",state.data.projects&&Array.isArray(state.data.projects.projects)?state.data.projects.projects.length:null);
    renderMetric("metric-proof",state.data.proof&&state.data.proof.counts?state.data.proof.counts.families:null);
    renderMetric("metric-research",countOf(state.data.research));
    renderMetric("metric-accepted",state.data.proof&&state.data.proof.counts?state.data.proof.counts.accepted_guest_proposals:null);
    applyLanguage();
    var now=new Intl.DateTimeFormat(state.lang==="ru"?"ru-RU":"en-GB",{hour:"2-digit",minute:"2-digit",timeZone:"UTC"}).format(new Date());
    $("status").textContent=(failed.length?tr("unavailable")+" ":"")+(state.lang==="ru"?"Обновлено, UTC ":"Updated, UTC ")+now+(failed.length?" · "+failed.join(", "):"");
  }
  document.querySelectorAll("[data-lang]").forEach(function(n){n.addEventListener("click",function(){state.lang=n.getAttribute("data-lang")==="ru"?"ru":"en";applyLanguage();});});
  $("refresh").addEventListener("click",load);
  window.SynaptResearchExchange={load:load};
  load();
})();