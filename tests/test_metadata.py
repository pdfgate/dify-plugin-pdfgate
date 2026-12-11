import importlib
import re
from pathlib import Path

import yaml
from dify_plugin import Tool
from dify_plugin.core.entities.plugin.setup import PluginConfiguration
from dify_plugin.entities.tool import ToolLabelEnum, ToolProviderConfiguration

ROOT = Path(__file__).resolve().parents[1]
TOOLS = [
    "generate_pdf",
    "compress_pdf",
    "watermark_pdf",
    "protect_pdf",
    "flatten_pdf",
    "extract_form_data",
    "add_form_fields",
    "get_document",
    "create_envelope",
    "send_envelope",
    "get_envelope",
    "void_envelope",
    "download_signed_documents",
    "create_recipient",
]


def load(rel):
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))


def test_manifest():
    m = load("manifest.yaml")
    PluginConfiguration.model_validate(m)
    assert m["author"] == "pdfgate" and m["name"] == "pdfgate"
    assert re.fullmatch(r"\d+\.\d+\.\d+", m["version"])
    assert (ROOT / "_assets" / m["icon"]).is_file()
    assert m["privacy"] == "PRIVACY.md" and (ROOT / "PRIVACY.md").is_file()
    assert m["repo"] == "https://github.com/pdfgate/dify-plugin-pdfgate"
    assert m["contact"] == "support@pdfgate.com"
    assert m["meta"]["runner"] == {"language": "python", "version": "3.12", "entrypoint": "main"}
    assert m["plugins"]["tools"] == ["provider/pdfgate.yaml"]
    # The plugin daemon accepts only the tags the SDK knows.
    assert m["tags"] and set(m["tags"]) <= {t.value for t in ToolLabelEnum}
    assert set(m["network"]["domains"]) == {"api.pdfgate.com", "api-sandbox.pdfgate.com"}


def test_user_agent_carries_the_manifest_version():
    from tools import pdfgate_api

    assert pdfgate_api.USER_AGENT == f"dify-plugin-pdfgate/{load('manifest.yaml')['version']}"


def test_every_called_host_is_declared_in_the_manifest():
    from tools import pdfgate_api

    declared = set(load("manifest.yaml")["network"]["domains"])
    assert {pdfgate_api.SANDBOX_URL.removeprefix("https://"), pdfgate_api.LIVE_URL.removeprefix("https://")} == declared


def test_provider_lists_every_tool_and_the_api_key():
    p = load("provider/pdfgate.yaml")
    assert p["tools"] == [f"tools/{t}.yaml" for t in TOOLS]
    assert sorted(f.stem for f in (ROOT / "tools").glob("*.yaml")) == sorted(TOOLS)
    credential = p["credentials_for_provider"]["api_key"]
    assert credential["type"] == "secret-input" and credential["required"] is True
    assert set(p["identity"]["tags"]) == set(load("manifest.yaml")["tags"])
    assert p["identity"]["description"] == load("manifest.yaml")["description"]


def test_provider_and_tools_load_with_the_sdk_models(monkeypatch):
    # The SDK reads each tool file by its path from the plugin folder.
    monkeypatch.chdir(ROOT)
    config = ToolProviderConfiguration.model_validate(load("provider/pdfgate.yaml"))
    assert [tool.identity.name for tool in config.tools] == TOOLS


def test_each_tool_has_a_class_and_reads_only_declared_parameters():
    shared = (ROOT / "tools" / "pdfgate_api.py").read_text(encoding="utf-8")
    for name in TOOLS:
        spec = load(f"tools/{name}.yaml")
        assert spec["identity"]["name"] == name and spec["identity"]["author"] == "pdfgate"
        assert spec["extra"]["python"]["source"] == f"tools/{name}.py"
        module = importlib.import_module(f"tools.{name}")
        classes = [v for v in vars(module).values() if isinstance(v, type) and issubclass(v, Tool) and v is not Tool]
        assert len(classes) == 1, name

        source = (ROOT / "tools" / f"{name}.py").read_text(encoding="utf-8")
        declared = [parameter["name"] for parameter in spec["parameters"]]
        assert len(declared) == len(set(declared)), name
        for parameter in declared:
            assert f'"{parameter}"' in source or f'"{parameter}"' in shared, f"{name}: {parameter} is never read"
        # A parameter read with one of the helpers must be declared in the YAML.
        read = set(re.findall(r'tool_parameters(?:\.get\(|, )"(\w+)"', source))
        assert read <= set(declared), f"{name}: {read - set(declared)} is not declared"


def test_parameters_are_complete():
    for name in TOOLS:
        spec = load(f"tools/{name}.yaml")
        assert spec["description"]["human"]["en_US"] and spec["description"]["llm"]
        for parameter in spec["parameters"]:
            assert parameter["label"]["en_US"] and parameter["human_description"]["en_US"]
            assert parameter["form"] in {"llm", "form"}
            if parameter["form"] == "llm":
                assert parameter.get("llm_description"), f"{name}: {parameter['name']}"
            if parameter["type"] == "select":
                assert parameter["options"]
                if "default" in parameter:
                    assert parameter["default"] in [o["value"] for o in parameter["options"]]


def test_package_files_exist():
    for rel in ("README.md", "PRIVACY.md", "LICENSE", "main.py", "requirements.txt", ".difyignore"):
        assert (ROOT / rel).is_file(), rel
    requirements = (ROOT / "requirements.txt").read_text().split()
    assert all("==" in line for line in requirements)
