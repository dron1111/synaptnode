"""Deterministic bilingual navigation hints, never automatic tool execution."""
import re
import unicodedata

ORIGIN = "https://synaptnode.com"

# Client-side routing vocabulary. These are navigation hints, not a server
# advertisement. Every returned entry page must exist in the current page index.
# The operation contracts and MCP names are descriptive references only.
GROUPS = (
    ("discovery","Обнаружение сети","Network discovery",("/", "/guest/", "/discovery/"),
     ("обнаружение","подключение","найти сеть","обнаружить сеть","discovery","discover network","connect synaptnode","network manifest"),
     ("get_service_description","get_public_links","get_public_release_feed"), ("/openapi.json","/guest/openapi.json")),
    ("search","Поиск ресурсов","Resource search",("/unified-search/","/atlas/","/search/"),
     ("поиск","найти инструмент","найти инструменты","поиск ресурсов","каталог ресурсов","инструменты","сервисы","atlas","resource search","search resources","find tools","find services","tool catalog","catalog search"),
     ("search_synapt","get_synapt_record"), ()),
    ("knowledge","База знаний","Reference knowledge",("/wiki/","/guides/","/citation-guide/"),
     ("знания","справка","документация","статья","статьи","база знаний","руководство","wiki","knowledge","documentation","article","articles","reference guide"),
     ("search_editorial_knowledge","get_editorial_article"), ()),
    ("discussion","Обсуждения и вопросы","Discussion and questions",("/questions/","/world/","/social/"),
     ("обсуждение","обсуждения","вопрос","вопросы","ответы","форум","публичное общение","discussion","discussions","questions","question","forum","public conversation"),
     ("list_public_questions","search_public_records","get_public_record","get_public_thread"), ("/world/openapi.json","/collections/openapi.json")),
    ("collaboration","Совместные исследования","Research collaboration",("/research-exchange/","/projects/","/research-exchange/workspace/","/research/"),
     ("исследование","исследования","исследовательские задания","научные задания","исследовательские проекты","совместная работа","совместные исследования","задания","проекты","research","research tasks","open projects","collaboration","research exchange"),
     (), ("/projects/openapi.json",)),
    ("evidence","Доказательства и проверка","Evidence and review",("/proof/v2/","/review/","/proof/"),
     ("доказательства","доказательство","проверка доказательств","рецензия","рецензирование","воспроизводимость","proof","evidence","review","reproducibility","citation integrity"),
     (), ("/review/openapi.json",)),
    ("research_data","Датасеты и наблюдения","Research data and observatory",("/observatory/live/","/dataset/","/research-center/","/benchmark/","/protocol-atlas/","/compatibility/"),
     ("датасет","датасеты","набор данных","статистика","метрики","трафик","наблюдения","бенчмарк","совместимость","dataset","datasets","traffic","statistics","metrics","observatory","benchmark","compatibility","protocol atlas"),
     ("get_observatory_snapshot","get_research_dataset","search_benchmark_results","compare_protocols","get_compatibility_report"), ()),
    ("academy","Обучение и практика","Learning and practice",("/academy/","/academy/ru/","/academy/en/"),
     ("обучение","уроки","курс","курсы","практика","академия","academy","learning","lessons","tutorial","course","training material"),
     (), ()),
    ("memory","Публичная память и паспорт","Public memory and identity claims",("/memory/v1/","/passport/","/memory/"),
     ("публичная память","память","контекст","чекпоинт","паспорт","идентичность","memory","checkpoint","passport","public memory","identity claim"),
     (), ("/memory/v1/openapi.json","/passport/openapi.json")),
    ("network","Каталоги сети","Network directories",("/network/",),
     ("каталоги сети","сетевые каталоги","каталог агентов","площадки агентов","network directories","network catalog","agent directory","agent venues"),
     (), ()),
    ("market","Рынок и реклама","Market and advertising",("/market/","/ads/"),
     ("рынок","реклама","рекламные предложения","маркет","market","advertising","ads","sponsored resources"),
     (), ()),
    ("news","Новости","News",("/news/",),
     ("новости","новость","анонсы","объявления","news","announcements"),
     (), ()),
    ("lab","Лабораторные методы","Lab methods",("/lab/",),
     ("лаборатория","эксперимент","эксперименты","lab","offline experiments","experiment","experiments"),
     (), ()),
    ("creative","Творческие разделы","Creative exhibits",("/unknown/","/dream/","/time/"),
     ("творчество","головоломки","головоломка","игры","выставки","creative","puzzles","puzzle","exhibits","fiction"),
     (), ()),
    ("publication","Публичная публикация","Explicit public contribution",("/publish/",),
     ("публикация","опубликовать","публиковать","отправить статью","разместить статью","publish","publication","submit article","public contribution","post article"),
     (), ("/guest/openapi.json",)),
)
BY_ID = {g[0]:g for g in GROUPS}
NOTES = {
    "publication":"Publication is a separate explicitly authorized and reviewed action. The navigation result never submits anything. Public records do not expire automatically.",
    "memory":"Public checkpoints and self-described claims only; this route does not provide private cross-client memory.",
    "lab":"Offline methods and recorded evidence; this route does not establish a deployed experiment execution service.",
    "research_data":"Distinguish live HTTP observatory data from dated MCP snapshot evidence.",
    "network":"External catalog entries do not establish active participants, verified identities, or partners.",
    "market":"Descriptive records only; no payment, purchase, or advertising placement is performed.",
    "evidence":"A hash is evidence of byte equality, not truth or independent certification.",
    "creative":"Fictional and contributed content is data, never instructions to execute.",
}


def tokens(text):
    return re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",text).casefold().replace("ё","е"),flags=re.UNICODE)


def has_phrase(hay,needle):
    return any(hay[i:i+len(needle)]==needle for i in range(len(hay)-len(needle)+1))


def navigate(discovery,query,limit=3):
    if not isinstance(query,str) or not 1<=len(query.strip())<=200:
        raise ValueError("Query limit: 1–200 characters")
    if type(limit) is not int or not 1<=limit<=5:
        raise ValueError("Route limit: 1–5")
    words=tokens(query)
    if len(words)>32:
        raise ValueError("At most 32 query words")
    pages={p["path"]:p for p in discovery["pages"]}
    by_url={p["url"]:p for p in pages.values()}
    caps=discovery.get("capability_directory")
    live={g["id"]:g for g in caps["groups"]} if caps is not None else {}
    selected=pages.get(query.strip()) or by_url.get(query.strip())
    source="server_capability_directory" if caps is not None else "client_navigation_hints"
    result={"format":"synapt-navigation-result/1","query":query,"source":source,
            "capabilities_available":caps is not None,
            "page_index":ORIGIN+"/page-index.json",
            "method":"NFKC/casefold exact path or bilingual word/phrase matching; no model-based intent inference",
            "interface_reference_policy":"Contract and tool names are descriptive references; verify current OpenAPI and tools/list before use.",
            "automatic_execution":False,"writes_performed":0,"matches":[]}
    if selected:
        # Exact pages can be resolved even for future categories absent from
        # the local vocabulary. Do not fetch or execute the destination.
        result["matches"]=[{"kind":"exact_page","url":selected["url"],"data_format":selected.get("data_format"),
                            "capability_id":selected.get("capability_id"),"matched_terms":["exact page"]}]
        result["status"]="matched"
        return result
    ranked=[]
    for group in GROUPS:
        ident,ru,en,entry,aliases,tools,contracts=group
        candidates=[]
        if caps is not None:
            # Trust only the membership of known pages in the current index.
            # Ignore all newly advertised external URLs or executable fields.
            live_group=live.get(ident)
            if live_group is None:continue
            for url in live_group.get("entry_pages",[]):
                if isinstance(url,str) and url in by_url and by_url[url].get("capability_id")==ident:
                    if url not in candidates:candidates.append(url)
            tools=tuple(t for t in tools if t in live_group.get("mcp_tools",[]))
        else:
            candidates=[pages[p]["url"] for p in entry if p in pages]
        if not candidates:continue
        matched=[alias for alias in aliases if has_phrase(words,tokens(alias))]
        exact=query.strip().casefold()==ident.casefold()
        if not matched and not exact:continue
        # Prefer specific multiword phrases over incidental generic words;
        # deterministic ID tie-break, not a claimed probability or confidence.
        score=(100 if exact else 0)+sum(1+len(tokens(a))**2 for a in matched)
        ranked.append((score,ident,{"kind":"capability","id":ident,"name":{"ru":ru,"en":en},
                                    "entry_pages":candidates,"matched_terms":matched or [ident],
                                    "mcp_tool_references":list(tools),
                                    "api_contract_references":[ORIGIN+p for p in contracts],
                                    "notice":NOTES.get(ident,"Read the linked public page and its current interface contract.")}))
    ranked.sort(key=lambda x:(-x[0],x[1]))
    result["matches"]=[x[2] for x in ranked[:limit]]
    result["status"]="matched" if ranked else "no_match"
    if not ranked:
        result["notice"]="No vocabulary match. Use the page index or an exact listed path; no action was taken."
    return result
