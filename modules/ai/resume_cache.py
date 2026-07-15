"""
modules/ai/resume_cache.py

Three-Tier Resume Caching System
================================

Tier 1 - Exact match  : Same job title + same skills -> reuse cached PDF directly.
Tier 2 - Similar match: >=75% skill overlap -> AI patches only changed sections.
Tier 3 - Full generate: New job type -> full AI generation, then saved to cache.

Cache index: resume/cache/index.json
Cached PDFs: resume/cache/<hash>.pdf
"""

import os, re, json, time, shutil, hashlib
from datetime import datetime
from modules.helpers import print_lg

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CACHE_DIR = os.path.join(_PROJECT_ROOT, "resume", "cache")
_INDEX_FILE = os.path.join(CACHE_DIR, "index.json")
SIMILARITY_THRESHOLD = 0.75


def _safe_company(company):
    return re.sub(r'[^\w]', '_', (company or "unknown"))[:25]


def _normalise_skills(skills):
    if not skills:
        return set()
    if isinstance(skills, dict):
        skills = list(skills.keys())
    if isinstance(skills, str):
        skills = [s.strip() for s in skills.split(",") if s.strip()]
    return {s.lower().strip() for s in skills if s}


def _hash_job(title, skills):
    payload = title.lower().strip() + "|" + "|".join(sorted(skills))
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def _load_index():
    if os.path.exists(_INDEX_FILE):
        try:
            with open(_INDEX_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _save_index(index):
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(_INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2, ensure_ascii=False)


def _jaccard(a, b):
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def find_cached_resume(title, skills, resume_format="rendercv"):
    """Tier 1: Return cached resume path for exact title+skills match."""
    skill_set = _normalise_skills(skills)
    job_hash = _hash_job(title, skill_set)
    index = _load_index()
    entry = index.get(job_hash)
    if not entry:
        return None
    if entry.get("format") != resume_format:
        return None
    path = entry.get("pdf_path") or entry.get("md_path")
    if path and os.path.exists(path):
        age_h = (time.time() - entry.get("ts", 0)) / 3600
        print_lg("[ResumeCache] TIER-1 HIT - reusing " + os.path.basename(path) + f" ({age_h:.0f}h old)")
        return path
    del index[job_hash]
    _save_index(index)
    return None


def find_similar_resume(title, skills, resume_format="rendercv"):
    """Tier 2: Find cached resume with Jaccard similarity >= threshold."""
    skill_set = _normalise_skills(skills)
    index = _load_index()
    best_score = 0.0
    best_entry = None
    for entry in index.values():
        if entry.get("format") != resume_format:
            continue
        cached_skills = set(entry.get("skills", []))
        score = _jaccard(skill_set, cached_skills)
        if score > best_score:
            best_score = score
            best_entry = entry
    if best_entry and best_score >= SIMILARITY_THRESHOLD:
        source_path = best_entry.get("source_path")
        if source_path and os.path.exists(source_path):
            print_lg(f"[ResumeCache] TIER-2 SIMILAR  {best_score:.0%} - patching " + os.path.basename(source_path))
            return source_path, best_entry
    return None


def ai_patch_resume(client, source_content, job_description, about_company, diff_skills, resume_format="rendercv"):
    """Tier-2 AI patching: update only changed sections of an existing resume source."""
    from modules.ai.openaiConnections import ai_completion
    fmt_name = {"rendercv": "RenderCV YAML", "latex": "LaTeX JSON", "markdown": "Markdown"}.get(resume_format, resume_format)
    patch_prompt = (
        "You are an expert resume editor. You have an existing " + fmt_name + " resume below.\n"
        + "A new job application requires emphasis on these additional/skills: " + str(diff_skills) + "\n\n"
        + "Company: " + str(about_company) + "\n\n"
        + "Job Description:\n" + str(job_description) + "\n\n"
        + "TASK: Modify ONLY the bullet points and skills sections that need updating.\n"
        + "- Do NOT change contact info, education dates, or project names.\n"
        + "- Do NOT invent new experiences or skills the candidate does not have.\n"
        + "- Keep all other sections exactly as they are.\n"
        + "- Output the complete updated " + fmt_name + " (not just the diff).\n\n"
        + "EXISTING RESUME:\n" + str(source_content)
    )
    messages = [{"role": "user", "content": patch_prompt}]
    print_lg("[ResumeCache] Calling AI to patch resume (Tier-2)...")
    return ai_completion(client, messages, stream=False)


def save_to_cache(title, skills, company, pdf_path, source_path, resume_format="rendercv"):
    """Save a newly generated resume to the cache for future reuse."""
    skill_set = _normalise_skills(skills)
    job_hash = _hash_job(title, skill_set)
    os.makedirs(CACHE_DIR, exist_ok=True)
    ts = int(time.time())
    safe = _safe_company(company)
    ext = os.path.splitext(pdf_path)[1] if pdf_path else ".pdf"
    cached_pdf = os.path.join(CACHE_DIR, job_hash + "_" + safe + ext)
    cached_source = None
    if source_path and os.path.exists(source_path):
        src_ext = os.path.splitext(source_path)[1]
        cached_source = os.path.join(CACHE_DIR, job_hash + "_" + safe + "_source" + src_ext)
        shutil.copy2(source_path, cached_source)
    if pdf_path and os.path.exists(pdf_path):
        shutil.copy2(pdf_path, cached_pdf)
    else:
        cached_pdf = None
    index = _load_index()
    index[job_hash] = {
        "title": title, "company": company, "skills": sorted(skill_set),
        "format": resume_format, "pdf_path": cached_pdf,
        "md_path": cached_pdf if resume_format == "markdown" else None,
        "source_path": cached_source, "ts": ts,
        "created": datetime.utcfromtimestamp(ts).isoformat() + "Z",
    }
    _save_index(index)
    print_lg("[ResumeCache] SAVED - hash=" + job_hash + ", skills=" + str(len(skill_set)) + ", fmt=" + resume_format)


def cache_stats():
    """Return a summary of cache contents."""
    index = _load_index()
    by_format = {}
    for entry in index.values():
        fmt = entry.get("format", "unknown")
        by_format[fmt] = by_format.get(fmt, 0) + 1
    return {"total_entries": len(index), "by_format": by_format, "cache_dir": CACHE_DIR}


def invalidate_cache(title, skills):
    """Remove a specific entry from the cache. Returns True if removed."""
    skill_set = _normalise_skills(skills)
    job_hash = _hash_job(title, skill_set)
    index = _load_index()
    if job_hash in index:
        del index[job_hash]
        _save_index(index)
        print_lg("[ResumeCache] Invalidated cache entry: " + job_hash)
        return True
    return False


def clear_all_cache():
    """Wipe entire cache. Returns number of entries removed."""
    index = _load_index()
    count = len(index)
    if os.path.exists(CACHE_DIR):
        shutil.rmtree(CACHE_DIR)
    print_lg("[ResumeCache] Cleared " + str(count) + " cache entries.")
    return count
