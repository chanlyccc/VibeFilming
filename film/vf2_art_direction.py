"""Opt-in art packages and pre-compose visual reviews for the VF2 production plan."""
from __future__ import annotations

import json
import math
import re

from . import vf2_plan as plan_io


def bind(root, path, shots):
    path = plan_io.asset_ref(root, path)
    file = root / path
    spec = json.loads(file.read_text())
    card = spec["styleCard"]
    visual = spec["visualSpec"]
    for field in ("colorGrade", "lightingStyle", "texture", "lensLanguage", "lutId"):
        plan_io.required_text(card.get(field), field)
    palette = visual["palette"]
    if not 1 <= len(palette) <= 5 or any(not re.fullmatch(r"#[\da-fA-F]{6}", c["hex"]) for c in palette):
        raise ValueError("审美规格需要 1–5 个有效色值")
    if not visual["fontWhitelist"] or not visual["easingLibrary"] or "linear" in visual["easingLibrary"]:
        raise ValueError("字体和缓动白名单缺失或不合规")
    required = {shot["id"] for shot in shots}
    packages = spec["packages"]
    if set(packages) != required:
        raise ValueError("审美任务包与当前分镜不一致")
    dependencies = {card["lutId"]}
    for shot in shots:
        row = packages[shot["id"]]
        art = row["keyArt"]
        if art["source"] not in {"seedream", "case_library"}:
            raise ValueError(f"{shot['id']} 缺少视觉锚点")
        if art["source"] == "case_library" and art["matchScore"] < spec["thresholds"]["case"]:
            raise ValueError(f"{shot['id']} 案例匹配不足")
        dependencies.add(art["imageUrl"])
        if row.get("templateId"):
            template = spec["templates"][row["templateId"]]
            if row["templateScore"] < spec["thresholds"]["template"]:
                raise ValueError("模板匹配分不足")
            if set(row["params"]) != set(template["slots"]) or any(
                value not in template["slots"][k] for k, value in row["params"].items()
            ):
                raise ValueError(f"{shot['id']} 的渲染参数超出模板槽位")
            for name, expected in template["coreLockedFiles"].items():
                if plan_io.file_digest(plan_io.project_file(root, name)) != expected:
                    raise ValueError(f"已锁定的渲染模板发生改变：{name}")
        elif shot["route"] == "code2video":
            raise ValueError(f"{shot['id']} 的代码渲染需要准入模板")
    return {"path": path, "sha256": plan_io.file_digest(file),
            "assets": {p: plan_io.file_digest(plan_io.project_file(root,p)) for p in sorted(dependencies)}}


def require_reviews(root, plan, jobs):
    binding = plan.get("art_direction")
    if not binding:
        return
    spec = json.loads((root / binding["path"]).read_text())
    path = plan_io.project_file(root, spec["reviews"])
    reviewed = json.loads(path.read_text())
    if reviewed.get("revision") != plan["revision"]:
        raise ValueError("审美评审尚未对应当前导演计划")
    for shot, job in zip(plan["shots"], jobs, strict=True):
        result = reviewed["shots"].get(shot["id"], {})
        if result.get("source_sha256") != job["sha256"] or result.get("passed") is not True:
            raise ValueError(f"{shot['id']} 尚未通过当前素材审查")
        if any(f["severity"] == "error" for f in result["linterFindings"]):
            raise ValueError(f"{shot['id']} 仍有静态门禁错误")
        weights = spec["rubric"][spec["packages"][shot["id"]]["rubric"]]
        scores = result["vlmScores"]
        if any(type(scores.get(k)) not in (int,float) or not 0 <= scores[k] <= 100 for k in weights):
            raise ValueError("镜头评审维度不完整")
        score = sum(scores[k] * w for k,w in weights.items())
        if not math.isclose(sum(weights.values()),1) or score < spec["thresholds"]["quality"] or not result["rationale"].strip():
            raise ValueError(f"{shot['id']} 的视觉评分未通过")
