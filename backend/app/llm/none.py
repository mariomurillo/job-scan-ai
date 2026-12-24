from app.llm.base import ExtractedSkill


class NullExtractor:
    name = "none"

    def extract(self, job_text: str, timeout_s: float = 8.0) -> list[ExtractedSkill]:
        return []
