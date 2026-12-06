"""Project-backed six-layer director's board, shared by Studio, canvas and offline exports."""
from pathlib import Path
from html import escape
from urllib.parse import quote

from . import studio_vf2, vf2_plan

TEMPLATE = Path(__file__).resolve().parents[1] / "frontends/studio_vf2/direction.html"


def board(root, *, bundle=False):
    root = root.resolve()
    def safe(path):
        return studio_vf2.visible_file(root, path)
    def read(path):
        path = safe(path)
        return studio_vf2._read(root / path) if path else {}
    def refs(*pairs):
        return [(label, valid) for label, path in pairs if (valid := safe(path))]
    def card(title, hint, links=(), *, content="", status=None, image=None, color=None):
        return dict(title=title, hint=hint, links=links, content=content, image=safe(image),
                    status=status or ("有记录" if links or content else "待记录"), color=color)

    manifest = read("manifest.json")
    analysis = read("analysis.json")
    plan = read("director_plan.json").get("production") or {}
    delivery = read("delivery_manifest.json")
    files = delivery.get("files") or {}
    timeline = read(files.get("timeline"))
    revision = plan.get("revision")
    try:
        valid = bool(revision and vf2_plan.load_current(root.name, root))
    except (OSError, ValueError, TypeError, KeyError):
        valid = False
    current = bool(valid and revision == delivery.get("revision") == timeline.get("revision") and safe(files.get("video")))
    art_path = (plan.get("art_direction") or {}).get("path")
    art = read(art_path)
    packages = art.get("packages") or {}
    style = art.get("styleCard") or {}
    visual = art.get("visualSpec") or {}
    art_links = refs(("查看风格与任务包", art_path))
    cases_path = art.get("caseLibrary")
    cases = read(cases_path).get("entries", [])
    shots = plan.get("shots") or []
    fps = plan.get("fps") or 24
    provenance_path = "production/shot-techniques.json"
    provenance = read(provenance_path)
    techniques = provenance.get("shots", {}) if valid and revision == provenance.get("revision") else {}
    routes = {k: [] for k in ("Seedance", "Blender", "Three.js / WebGL", "Code2Video / Canvas", "素材复用")}
    unknown_video = []
    shot_items = []
    jobs = {}
    for s in shots:
        sid = s["id"]
        jobpath = f"shots/vf2/{sid}/job.json"
        job = read(jobpath)
        jobs[sid] = job if job.get("plan_revision") == revision else {}
        choice = s.get("tool_choice") or {}
        source = techniques.get(sid) or {}
        if source.get("source_sha256") and source["source_sha256"] == jobs[sid].get("sha256"):
            description = " ".join(source.get("layers", [])).lower()
        else:
            description = " ".join(str(x) for x in (s.get("title",""), choice.get("build",""), choice.get("renderer",""), packages.get(sid,{}).get("tool",""), job.get("model",""))).lower()
        route = s.get("route")
        tags = []
        for name, marks in (("Seedance",("seedance",)),("Blender",("blender",)),("Three.js / WebGL",("three.js","threejs","webgl")),("Code2Video / Canvas",("code2video","canvas"))):
            if any(m in description for m in marks) or (route=="code2video" and name=="Code2Video / Canvas" and not tags):
                tags.append(name)
        if route=="video" and not tags: unknown_video.append(sid)
        if route=="reuse":tags.append("素材复用")
        title=f"{s['start_frame']/fps:.2f}–{s['end_frame']/fps:.2f}s · {s.get('title') or sid}"
        item=(title, jobs[sid].get("path") or s.get("source"))
        shot_items.append((title,jobpath if jobs[sid] else None))
        for tag in tags:routes[tag].append(item)
    anchors = []
    for package in packages.values():
        anchor=package.get("keyArt") or {}
        path=safe(anchor.get("imageUrl"))
        if path and path not in anchors: anchors.append(path)
    trackrows = (analysis.get("audio") or {}).get("tracks") or []
    track_links=refs(*[(t.get("role","音轨"),(t.get("source") or {}).get("path")) for t in trackrows])
    materials=(analysis.get("inputs") or {}).get("assets",[])
    visual_links=[] if bundle else refs(*[(Path(a['path']).name,a['path']) for a in materials if a.get('path') and a.get('media_kind') in {'image','video'}])
    review_path=art.get("reviews")
    review=read(review_path)
    checked=(review.get("shots") or {}) if valid and revision and review.get("revision")==revision else {}
    checked={sid:r for sid,r in checked.items() if sid in jobs and jobs[sid].get("sha256") and jobs[sid]["sha256"]==r.get("source_sha256")}
    passing=sum(row.get("passed") is True for row in checked.values())
    lint_count=sum('linterFindings' in row for row in checked.values())
    status=f"{passing}/{len(shots)} 镜通过" if checked else '待审查'
    reviewlinks=refs(("逐镜审核",review_path)) if checked else []
    proof=refs(("成片核验",files.get("verification")),("审片结论",files.get("review"))) if current else []
    patch_count=sum(len(row.get("patches") or []) for row in checked.values())
    def deliver_links(*pairs):return refs(*pairs) if current else []
    sections=[
      ("L0","输入层","并行读取",[
        card("文字与创意","故事、限制、风格与本轮反馈",refs(("项目简报","manifest.json")),content=str(manifest.get("brief") or "")),
        card("画面与素材","参考方法、素材职责、可剪区间",visual_links or refs(("视觉分析","analysis.json"))),
        card("音乐与声音","节拍、段落、词头、能量与停顿",track_links+refs(("合并分析","analysis.json")),content=" · ".join(f"{t['estimated_bpm']} BPM" for t in trackrows if t.get('estimated_bpm')))]),
      ("L1","创意规划","故事 → 逐镜方案",[
        card("剧本引擎","人物目标、阻力、结果与情绪弧",refs(("剧本","script.md"))),
        card("Director Plan","逐镜决定起止、景别、运动、音乐锚点与工具",refs(("编导方案","director_plan.json"),("已核实的制作图层",provenance_path if techniques else None))+refs(*shot_items),content=f"{len(shots)} 个镜头" if shots else "")]),
      ("L2","审美中台","设定全片视觉基准",[
        card("导演风格卡","色调、布光、质感与镜头语言",art_links,content=" · ".join(str(style[k]) for k in ("colorGrade","lightingStyle","texture","lensLanguage") if style.get(k))),
        card("视觉规格","调色板、字体、缓动与共用 LUT",art_links,content=" · ".join(str(x) for x in [*(c.get('hex') for c in visual.get('palette',[])),*visual.get('fontWhitelist',[]),*visual.get('easingLibrary',[]),style.get('lutId')] if x)),
        card("Seedream 定调图","风格卡结合分镜描述，确定构图与光影",refs(*[(f"Key Art {i+1}",p) for i,p in enumerate(anchors)]),image=anchors[0] if anchors else None),
        card("案例库检索","无合适定调图时，按情绪、风格和运动检索参考",refs(("查看案例与采用方法",cases_path)),content=f"{len(cases)} 个参考案例" if cases else ""),
        card("逐镜视觉锚点","将选定的图像、调色与机位交给每条生成分支",art_links,content=f"{sum(bool(safe((p.get('keyArt') or {}).get('imageUrl'))) for p in packages.values())}/{len(shots)} 镜有参考图" if packages else "")]),
      ("L3","路由生成","可叠加的工具分支",[
        card(name,hint,refs(*routes[name]),content='\n'.join(t for t,p in routes[name]),status=f"{len(routes[name])} 镜" if routes[name] else "未选用" if shots else "待编导",color=color)
        for name,hint,color in [("Seedance","写实人物、真实材质与动态底片","violet"),("Blender","三维实体、布光与精密运镜","cyan"),("Three.js / WebGL","空间穿越、交互场景与程序渲染","cyan"),("Code2Video / Canvas","场内文字、环境反应、合成图层与字幕","cyan"),("素材复用","已有动态素材、原镜或已渲染的合成片段","slate")]]+
        [card("黄金模板与任务包","可调参数槽 · 锁定核心文件 · Key Art 准入",art_links,content=f"{len(art.get('templates',{}))} 个模板记录" if art else "")]+
        ([card("其他视频模型","按当前项目的真实视频路由执行",content='、'.join(unknown_video))] if unknown_video else [])),
      ("L4","质量门禁","逐镜审核与修复",[
        card("闸一 · 静态检查","模板、调色、材质、排版与时间规范",reviewlinks,status=f"{lint_count} 镜有检查记录" if lint_count else "待检查"),
        card("闸二 · 视觉审查","Key Art 对照多帧，记录构图、光影、材质与修复意见",reviewlinks,status=status),
        card("修复与降级","按 Patch 重试 → 换模板 → 获准的视频生成 → 可用动态素材",reviewlinks,content=f"当前评审含 {patch_count} 条结构化 Patch" if checked else "",status="策略可查" if art else "待配置")]),
      ("L5","合成交付","返回成片复核",[
        card("节拍与剪辑","检查切点、动作峰值和高潮密度",deliver_links(("成片时间轴",files.get("timeline")),("接镜对照",files.get("seam_evidence")))),
        card("歌词字幕","逐词与可辨人声对齐，保留安全区",deliver_links(("字幕文件",files.get("subtitles")),("字幕时间轴",files.get("timeline"))) if (timeline.get("code2video") or {}).get("caption_intervals") else [],status="本版无字幕" if current and not (timeline.get("code2video") or {}).get("caption_intervals") else None),
        card("统一调色","按风格卡的 LUT 复核跨工具色差",art_links,content=str(style.get("lutId") or "")),
        card("成片输出","播放母版、查看版本与验收",deliver_links(("播放成片",files.get("video")))+proof,status="已验收" if current and delivery.get("status")=="passed" else "待验收" if current else "待合成")])]
    return dict(title=manifest.get("title") or manifest.get("name") or root.name,edition=delivery.get("edition") if current else None,
                layers=sections,valid=valid,shot_count=len(shots))


def paths(model):
    return {p for _,_,_,cards in model["layers"] for c in cards for p in [c["image"],*(path for _,path in c["links"])] if p}


def render(model, *, bundle=False):
    def url(p):return quote(p,safe="/")
    def h(s):return escape(str(s),quote=True)
    rows=[]
    for key,title,subtitle,cards in model["layers"]:
        nodes=[]
        for c in cards:
            links="".join(f'<a target="_blank" rel="noopener" href="{url(p)}">{h(label)} ↗</a>' for label,p in c['links'])
            preview=(f'<img loading="lazy" alt="当前镜头视觉锚点" src="{url(c["image"])}">' if c['image'] else '')
            nodes.append(f'<details class="node {h(c["color"] or "")}"><summary><span class="node-state">{h(c["status"])}</span><b>{h(c["title"])}</b><small>{h(c["hint"])}</small></summary><div class="node-body">{preview}<p>{h(c["content"])}</p>{links or "<small>此节点尚无可打开的文件。</small>"}</div></details>')
        rows.append(f'<section class="layer {key}" id="{key}"><div class="axis"><span>{key}</span><h2>{title}</h2><small>{subtitle}</small></div><div class="cards">{"".join(nodes)}</div></section>')
    template=TEMPLATE.read_text()
    if bundle:
        template=template.replace('href="canvas.html">原工作流画布 ↗', 'href="../index.html">项目首页 ↗')
    return template.replace("{{PROJECT}}",h(model["edition"] or model["title"])).replace("{{SHOTS}}",str(model['shot_count'])).replace("{{LAYERS}}","".join(rows))
