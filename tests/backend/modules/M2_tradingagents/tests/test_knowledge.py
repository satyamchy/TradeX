import hashlib
from dataclasses import replace

import pytest

from modules.M2_tradingagents.knowledge import (
    AGENT_ID, FileKnowledgeProvider, KnowledgeDoc, KnowledgeError, render_block,
)
from modules.M2_tradingagents.schemas import AnalysisRequest
from modules.M2_tradingagents.service import TradingAgentsService
from modules.M2_tradingagents.settings import M2Settings

from .conftest import FakeGraph


def write(path, text, encoding="utf-8"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode(encoding))
    return path


# ------------------------------------------------------------------ provider


def test_missing_optional_file_is_simply_no_knowledge(tmp_path):
    assert FileKnowledgeProvider(tmp_path / "none.txt").get(AGENT_ID) is None


def test_missing_explicit_file_is_an_error(tmp_path):
    with pytest.raises(KnowledgeError, match="not found"):
        FileKnowledgeProvider(tmp_path / "none.txt", required=True).get(AGENT_ID)


def test_blank_file_is_no_knowledge(tmp_path):
    assert FileKnowledgeProvider(write(tmp_path / "k.txt", "  \n\n ")).get(AGENT_ID) is None


def test_reads_text_with_version_hash_and_tolerates_a_bom(tmp_path):
    path = write(tmp_path / "k.txt", "\ufeffAvoid stocks under ASM stage 4.\nRBI meets Friday.\n")
    doc = FileKnowledgeProvider(path).get(AGENT_ID)
    expected = "Avoid stocks under ASM stage 4.\nRBI meets Friday."
    assert doc.text == expected and doc.source == "file" and not doc.truncated
    assert doc.version == hashlib.sha256(expected.encode()).hexdigest()[:12] and doc.chars == len(expected)


def test_edits_apply_to_the_next_read_and_change_the_version(tmp_path):
    path = write(tmp_path / "k.txt", "first")
    provider = FileKnowledgeProvider(path)
    v1 = provider.get(AGENT_ID).version
    write(path, "second")
    assert provider.get(AGENT_ID).version != v1


def test_long_text_is_cut_at_a_line_boundary(tmp_path):
    text = "\n".join(f"line {i:03d} " + "x" * 20 for i in range(100))
    doc = FileKnowledgeProvider(write(tmp_path / "k.txt", text), max_chars=500).get(AGENT_ID)
    assert doc.truncated and doc.chars <= 500 and doc.text.splitlines()[-1].startswith("line ")
    assert not doc.text.endswith("x" * 21)            # cut on a whole line, not mid-line
    assert doc.version == hashlib.sha256(text.strip().encode()).hexdigest()[:12]   # hash covers the full text


def test_undecodable_file_is_an_error(tmp_path):
    path = tmp_path / "k.txt"
    path.write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(KnowledgeError, match="cannot read"):
        FileKnowledgeProvider(path).get(AGENT_ID)


def test_rendered_block_frames_the_text_as_background():
    block = render_block(KnowledgeDoc(text="Nifty is range bound.", source="file", version="abc", chars=21))
    assert block.startswith("--- OPERATOR KNOWLEDGE") and "Nifty is range bound." in block
    assert "never overrides" in block and block.rstrip().endswith("(say so in your report).")


# ------------------------------------------------------------------ service wiring


def run(service):
    return service.analyze(AnalysisRequest(symbol="RELIANCE"))


def test_default_file_location_is_used_and_reported(settings, sleeps):
    write(settings.data_dir / "knowledge" / "knowledge.txt", "Reliance: Jio listing expected next quarter.")
    result = run(TradingAgentsService(settings, graph_factory=FakeGraph, sleep=sleeps.append))
    graph = FakeGraph.instances[0]
    assert "Jio listing expected" in graph.knowledge_block and graph.knowledge_block.startswith("--- OPERATOR KNOWLEDGE")
    assert result.knowledge.source == "file" and result.knowledge.chars == len("Reliance: Jio listing expected next quarter.")
    assert "Jio" not in result.model_dump_json()               # the text itself is not echoed in the JSON for Module 3


def test_no_file_means_no_knowledge_and_no_warning(settings, sleeps):
    result = run(TradingAgentsService(settings, graph_factory=FakeGraph, sleep=sleeps.append))
    assert FakeGraph.instances[0].knowledge_block is None and result.knowledge is None and result.warnings == []


def test_explicit_missing_file_warns_but_the_analysis_still_runs(settings, sleeps, tmp_path):
    service = TradingAgentsService(replace(settings, knowledge_file=tmp_path / "gone.txt"),
                                   graph_factory=FakeGraph, sleep=sleeps.append)
    result = run(service)
    assert result.status == "COMPLETED" and result.knowledge is None
    assert result.warnings[0].startswith("KNOWLEDGE_UNAVAILABLE")


def test_truncation_is_reported(settings, sleeps):
    write(settings.data_dir / "knowledge" / "knowledge.txt", "\n".join(["fact " * 10] * 100))
    result = run(TradingAgentsService(replace(settings, knowledge_max_chars=300), graph_factory=FakeGraph, sleep=sleeps.append))
    assert result.knowledge.truncated and result.knowledge.chars <= 300
    assert any(w.startswith("KNOWLEDGE_TRUNCATED") for w in result.warnings)


def test_can_be_switched_off(settings, sleeps):
    write(settings.data_dir / "knowledge" / "knowledge.txt", "something")
    result = run(TradingAgentsService(replace(settings, knowledge_enabled=False), graph_factory=FakeGraph, sleep=sleeps.append))
    assert FakeGraph.instances[0].knowledge_block is None and result.knowledge is None


def test_a_database_provider_can_be_plugged_in_later(settings, sleeps):
    class DbProvider:                      # what the future DB-backed provider looks like
        def get(self, agent_id):
            assert agent_id == AGENT_ID
            return KnowledgeDoc(text="from the database", source="db", version="v7", chars=17)

    result = run(TradingAgentsService(settings, graph_factory=FakeGraph, knowledge_provider=DbProvider(), sleep=sleeps.append))
    assert "from the database" in FakeGraph.instances[0].knowledge_block
    assert (result.knowledge.source, result.knowledge.version) == ("db", "v7")


def test_settings_from_env_for_dhan_and_knowledge(tmp_path):
    s = M2Settings.from_env({"M2_DHAN_ENABLED": "true", "M2_DHAN_USE_BY_DEFAULT": "yes", "M2_DHAN_FALLBACK_TO_YAHOO": "0",
                             "M2_DHAN_TIMEOUT_SECONDS": "30", "M2_KNOWLEDGE_FILE": str(tmp_path / "k.txt"),
                             "M2_KNOWLEDGE_MAX_CHARS": "1200", "M2_KNOWLEDGE_ENABLED": "false", "M2_DATA_DIR": str(tmp_path)})
    assert (s.dhan_enabled, s.dhan_use_by_default, s.dhan_fallback_to_yahoo, s.dhan_timeout_seconds) == (True, True, False, 30.0)
    assert s.knowledge_path == tmp_path / "k.txt" and s.knowledge_file_is_explicit
    assert (s.knowledge_max_chars, s.knowledge_enabled) == (1200, False)


def test_settings_defaults_are_safe(tmp_path):
    s = M2Settings.from_env({"M2_DATA_DIR": str(tmp_path)})
    assert (s.dhan_enabled, s.dhan_use_by_default, s.dhan_fallback_to_yahoo) == (False, False, True)
    assert s.knowledge_path == tmp_path.resolve() / "knowledge" / "knowledge.txt" and not s.knowledge_file_is_explicit


def test_dhan_base_url_must_be_https():
    with pytest.raises(ValueError, match="https"):
        M2Settings.from_env({"M2_DHAN_BASE_URL": "http://evil.example/v2"})
