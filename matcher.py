"""Explainable Singapore Job-Match Engine & SkillsFuture Subsidy Calculator.

Deterministic 0-100% transparent scoring modeled on Singapore's SkillsFuture
Skills Framework (ICT & Digital Economy):
  - 75% Weighted Skill Alignment (Core Technical, Cloud/DevOps, Critical Core)
  - 15% Monthly SGD Salary Fit
  - 10% Singapore District & Work-Mode Fit (Hybrid / Remote / On-site)

Also computes "1-Skill-Away" unlock recommendations with private candidate-only
SkillsFuture Credit + $4,000 SkillsFuture Level-Up (MCES age >= 40) + WSG CCP
out-of-pocket fee estimates.
"""

from __future__ import annotations

from typing import Any

# Tier confidence multipliers for verified vs self-claimed credentials
TIER_WEIGHTS = {
    "verified": 1.00,   # legacy verified tier (not issued by this app)
    "evidenced": 0.90,  # Project / portfolio / certification evidenced
    "claimed": 0.75,    # Self-declared profile skill
}


def _norm(skill: str) -> str:
    return skill.strip().lower()


def compute_course_subsidy(
    course: dict[str, Any], user: dict[str, Any]
) -> dict[str, Any]:
    """Compute illustrative, unverified fee estimates."""
    full_fee = float(course["full_fee_sgd"])
    residency = user.get("residency", "Unknown")
    age = int(user.get("age", 30))
    sf_balance = float(user.get("skillsfuture_credit_sgd", 0))
    levelup_balance = float(user.get("levelup_credit_sgd", 0))

    # SSG base funding rate by residency & age (Mid-Career Enhanced Subsidy >= 40)
    if residency == "SC" and age >= 40:
        ssg_rate = 0.90
        scheme_label = "90% MCES (Age 40+ SC)"
    elif residency == "SC":
        ssg_rate = 0.70
        scheme_label = "70% SSG Baseline (SC)"
    elif residency == "PR":
        ssg_rate = 0.70
        scheme_label = "70% SSG Baseline (PR)"
    else:
        ssg_rate = 0.0
        scheme_label = "Standard tuition (no assumed subsidy)"

    if course.get("wsg_ccp"):
        ssg_rate = max(ssg_rate, 0.90 if residency in ("SC", "PR") else 0.0)
        scheme_label = "Up to 90% WSG CCP Funding"

    after_ssg = round(full_fee * (1.0 - ssg_rate), 2)

    # Apply SkillsFuture Credit (opening + top-up) & $4,000 Level-Up Credit (if eligible)
    levelup_used = 0.0
    if residency == "SC" and age >= 40 and course.get("levelup_eligible") and levelup_balance > 0:
        levelup_used = min(after_ssg, levelup_balance)
    rem_after_levelup = round(after_ssg - levelup_used, 2)

    sf_used = min(rem_after_levelup, sf_balance) if residency == "SC" else 0.0
    net_cash = round(max(0.0, rem_after_levelup - sf_used), 2)

    return {
        "full_fee_sgd": round(full_fee, 2),
        "ssg_subsidy_pct": int(round(ssg_rate * 100)),
        "ssg_subsidy_sgd": round(full_fee - after_ssg, 2),
        "after_ssg_sgd": after_ssg,
        "levelup_used_sgd": round(levelup_used, 2),
        "skillsfuture_used_sgd": round(sf_used, 2),
        "net_out_of_pocket_sgd": net_cash,
        "scheme_label": scheme_label,
    }


def evaluate_job_match(
    job: dict[str, Any],
    user: dict[str, Any],
    courses: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate a single job against a self-reported user profile."""
    user_skills_map: dict[str, dict[str, Any]] = {}
    for sk in user.get("skills", []):
        user_skills_map[_norm(sk["name"])] = sk

    required_skills: list[dict[str, Any]] = job.get("required_skills", [])
    total_weight = sum(float(s.get("weight", 1.0)) for s in required_skills) or 1.0

    matched_skills: list[dict[str, Any]] = []
    missing_skills: list[dict[str, Any]] = []
    earned_weight = 0.0

    for req in required_skills:
        req_name = req["name"]
        req_weight = float(req.get("weight", 1.0))
        hit = user_skills_map.get(_norm(req_name))
        if hit:
            tier = hit.get("tier", "claimed")
            mult = TIER_WEIGHTS.get(tier, 0.85)
            earned_weight += req_weight * mult
            matched_skills.append(
                {
                    "name": req_name,
                    "category": req.get("category", "core"),
                    "tier": tier,
                    "weight": req_weight,
                }
            )
        else:
            missing_skills.append(
                {
                    "name": req_name,
                    "category": req.get("category", "core"),
                    "weight": req_weight,
                }
            )

    # 1. Weighted Skills (0..75)
    skills_ratio = min(1.0, earned_weight / total_weight)
    skills_score = round(skills_ratio * 75.0, 1)

    # 2. Monthly SGD Salary Fit (0..15)
    target_sal = float(user.get("target_salary_sgd", 6500))
    sal_min = float(job.get("salary_min_sgd", 5000))
    sal_max = float(job.get("salary_max_sgd", 8000))
    if sal_max >= target_sal:
        if sal_min >= target_sal * 0.9:
            salary_score = 15.0
        else:
            salary_score = 13.0
    else:
        gap_ratio = max(0.0, sal_max / max(target_sal, 1.0))
        salary_score = round(gap_ratio * 15.0, 1)

    # 3. Singapore District & Work-Mode Fit (0..10)
    pref_mode = (user.get("preferred_work_mode") or "Hybrid").lower()
    job_mode = (job.get("work_mode") or "Hybrid").lower()
    pref_district = (user.get("district") or "").lower()
    job_district = (job.get("district") or "").lower()

    location_score = 0.0
    if job_mode == "remote" or job_mode == pref_mode:
        location_score += 7.0
    elif job_mode == "hybrid":
        location_score += 5.5
    else:
        location_score += 3.5

    if not pref_district or pref_district == "any" or pref_district in job_district:
        location_score += 3.0
    else:
        location_score += 1.5
    location_score = round(min(10.0, location_score), 1)

    total_score = int(round(min(100.0, skills_score + salary_score + location_score)))

    # Map missing skills -> recommended SkillsFuture / WSG CCP courses
    recommended_courses: list[dict[str, Any]] = []
    seen_course_ids: set[int] = set()
    for miss in missing_skills:
        miss_key = _norm(miss["name"])
        for c in courses:
            if c.get("status", "active") != "active":
                continue
            c_skills = [_norm(x) for x in c.get("skills_covered", [])]
            if miss_key in c_skills and c["id"] not in seen_course_ids:
                seen_course_ids.add(c["id"])
                subsidy = compute_course_subsidy(c, user)
                # Projected score gain if this single skill is unlocked as resume-evidenced
                gain_pct = int(round((miss["weight"] / total_weight) * 75.0 * TIER_WEIGHTS["evidenced"]))
                recommended_courses.append(
                    {
                        **c,
                        "unlocks_skill": miss["name"],
                        "projected_gain_pct": gain_pct,
                        "projected_score": min(100, total_score + gain_pct),
                        "subsidy": subsidy,
                    }
                )

    is_one_skill_away = len(missing_skills) == 1 and total_score >= 60

    return {
        "job": job,
        "match_score": total_score,
        "breakdown": {
            "skills": skills_score,
            "skills_max": 75,
            "salary": salary_score,
            "salary_max": 15,
            "location": location_score,
            "location_max": 10,
        },
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "is_one_skill_away": is_one_skill_away,
        "recommended_courses": recommended_courses,
    }


def rank_jobs_for_user(
    jobs: list[dict[str, Any]],
    user: dict[str, Any],
    courses: list[dict[str, Any]],
    min_score: int = 0,
    query: str | None = None,
    work_mode: str | None = None,
) -> list[dict[str, Any]]:
    """Score, filter, and rank all Singapore jobs for the signed-in candidate."""
    results = []
    q_norm = (query or "").strip().lower()
    m_norm = (work_mode or "").strip().lower()

    for job in jobs:
        if job.get("status", "active") != "active":
            continue
        if m_norm and m_norm != "all" and job.get("work_mode", "").lower() != m_norm:
            continue
        if q_norm:
            haystack = " ".join(
                [
                    job.get("title", ""),
                    job.get("company", ""),
                    job.get("district", ""),
                    job.get("sector", ""),
                    " ".join(s["name"] for s in job.get("required_skills", [])),
                ]
            ).lower()
            if q_norm not in haystack:
                continue

        evaluated = evaluate_job_match(job, user, courses)
        if evaluated["match_score"] >= min_score:
            results.append(evaluated)

    results.sort(key=lambda item: (-item["match_score"], -item["job"]["salary_max_sgd"]))
    return results
