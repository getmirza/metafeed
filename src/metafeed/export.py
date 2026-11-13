"""Markdown export of one project's daily feed. Public content only: titles, summaries, links."""

from __future__ import annotations

from pymongo.database import Database

ORIGIN_FA = {
    "own": "از منبع‌های همین پروژه",
    "catalog": "پیشنهاد از بیرون (فهرست منبع‌ها)",
    "public_project": "پیشنهاد از بیرون (منبع پروژه‌های عمومی دیگر)",
}


def feed_markdown(db: Database, project_id: str, day: str) -> str:
    project = db.projects.find_one({"_id": project_id}) or {"title": project_id, "topic": ""}
    sources = list(db.project_sources.find({"project_id": project_id}).sort("created_at", 1))
    entries = list(
        db.feed_entries.find({"project_id": project_id, "day": day}).sort([("score", -1)])
    )
    lines = [
        f"# فید نمونه: {project['title']}",
        "",
        f"پروژه: `{project_id}` · موضوع: {project.get('topic', '')} · روز: {day} (وقت تهران)",
        "",
        "منبع‌های پروژه: "
        + ("، ".join(f"[{s.get('title') or s['url']}]({s['url']})" for s in sources) or "ندارد"),
        "",
        f"تعداد مورد: {len(entries)} · از بیرون: {sum(1 for e in entries if e.get('outside'))}",
        "",
    ]
    for n, e in enumerate(entries, 1):
        lines += [
            f"## {n}. {e['title']}",
            f"- امتیاز: {e['score']:.2f} · {ORIGIN_FA.get(e.get('origin', 'own'), e.get('origin'))}",
            f"- **چرا اینجاست:** {e['why_fa']}",
            f"- **خلاصه** ({e.get('summary_model')}): {e['summary']}",
        ]
        for link in e.get("links", [])[:3]:
            lines.append(f"- منبع: [{link['source_id']}]({link['url']})")
        lines.append("")
    return "\n".join(lines)
