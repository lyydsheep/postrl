from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

from postrl.sandbox.base import SandboxBackend, SandboxConfig
from postrl.schemas.task import TaskSpec
from postrl.schemas.trajectory import EvalOutcome

_JUNIT_XML_PATH = "/tmp/postrl_junit.xml"
_RESET_TESTS_CMD = "if [ -d tests ]; then git checkout HEAD -- tests/ && git clean -fd tests/; fi"
_FAILURE_TAGS = frozenset({"failure", "error", "skipped"})


def _testcase_passed(testcase: ET.Element) -> bool:
    return not any(child.tag in _FAILURE_TAGS for child in testcase)


def _iter_testcases(xml_text: str) -> list[tuple[str, str, bool]]:
    if not xml_text.strip():
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    cases: list[tuple[str, str, bool]] = []
    for tc in root.iter("testcase"):
        classname = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "")
        cases.append((classname, name, _testcase_passed(tc)))
    return cases


def _junit_to_canonical_nodeid(classname: str, raw_name: str) -> str:
    base_name = raw_name.split("[", 1)[0]
    if not classname:
        return base_name
    parts = classname.split(".")
    class_parts: list[str] = []
    while len(parts) > 1 and parts[-1][:1].isupper():
        class_parts.append(parts.pop())
    class_parts.reverse()
    file_path = "/".join(parts) + ".py"
    return "::".join([file_path, *class_parts, base_name])


def _nodeid_to_expected(nodeid: str) -> tuple[str, str] | None:
    parts = nodeid.split("::")
    if len(parts) < 2:
        return None
    file_part = parts[0].removeprefix("./").removesuffix(".py")
    module_dotted = file_part.replace("/", ".")
    class_parts = parts[1:-1]
    expected_classname = ".".join([module_dotted, *class_parts]) if class_parts else module_dotted
    expected_name = parts[-1]
    return expected_classname, expected_name


def parse_junit_xml(xml_text: str) -> dict[str, list[bool]]:
    results: dict[str, list[bool]] = {}
    for classname, raw_name, passed in _iter_testcases(xml_text):
        nodeid = _junit_to_canonical_nodeid(classname, raw_name)
        results.setdefault(nodeid, []).append(passed)
    return results


def score_nodeids(
    xml_text: str,
    target_nodeids: list[str],
) -> tuple[int, int, dict[str, bool]]:
    cases = _iter_testcases(xml_text)
    per_test: dict[str, bool] = {}

    for target in target_nodeids:
        expected = _nodeid_to_expected(target)
        if expected is None:
            per_test[target] = False
            continue
        expected_classname, expected_name = expected
        exact_param = "[" in expected_name
        matches = [
            passed
            for classname, raw_name, passed in cases
            if classname == expected_classname
            and (
                raw_name == expected_name
                if exact_param
                else raw_name.split("[", 1)[0] == expected_name
            )
        ]
        per_test[target] = bool(matches) and all(matches)

    passed_count = sum(1 for target in target_nodeids if per_test[target])
    return passed_count, len(target_nodeids), per_test


def _write_artifacts(
    artifacts_dir: Path | None,
    model_patch: str,
    log_text: str,
) -> tuple[str | None, str | None]:
    if artifacts_dir is None:
        return None, None
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    patch_file = artifacts_dir / "patch.diff"
    log_file = artifacts_dir / "test.log"
    patch_file.write_text(model_patch, encoding="utf-8")
    log_file.write_text(log_text, encoding="utf-8")
    return str(patch_file), str(log_file)


def evaluate_patch(
    task: TaskSpec,
    model_patch: str,
    sandbox_factory: Callable[[], SandboxBackend],
    artifacts_dir: Path | None = None,
    timeout_sec: int = 120,
) -> EvalOutcome:
    config = SandboxConfig(
        image=task.env_image,
        base_commit=task.base_commit,
        default_timeout_sec=timeout_sec,
    )

    with sandbox_factory() as sandbox:
        sandbox.start(config)

        if model_patch.strip():
            apply_res = sandbox.apply_patch(model_patch)
            if apply_res.exit_code != 0:
                log_text = (
                    f"model_patch failed to apply (exit_code={apply_res.exit_code})\n"
                    f"--- stdout ---\n{apply_res.stdout}\n"
                    f"--- stderr ---\n{apply_res.stderr}\n"
                )
                patch_path, test_log_path = _write_artifacts(artifacts_dir, model_patch, log_text)
                return EvalOutcome(
                    resolved=False,
                    patch_applied=False,
                    f2p_passed=0,
                    f2p_total=len(task.fail_to_pass),
                    p2p_passed=0,
                    p2p_total=len(task.pass_to_pass),
                    regression_count=0,
                    patch_path=patch_path,
                    test_log_path=test_log_path,
                )

        sandbox.exec(_RESET_TESTS_CMD, timeout=timeout_sec)

        test_patch_res = sandbox.apply_patch(task.test_patch)
        if test_patch_res.exit_code != 0:
            detail = test_patch_res.stderr.strip() or test_patch_res.stdout.strip()
            raise RuntimeError(
                f"Failed to apply official test_patch for task {task.task_id} "
                f"(exit_code={test_patch_res.exit_code}): {detail}"
            )

        test_cmd = f"{task.test_cmd} --junitxml={_JUNIT_XML_PATH}"
        exec_res = sandbox.exec(test_cmd, timeout=timeout_sec)

        if exec_res.timed_out:
            xml_text = ""
        else:
            try:
                xml_text = sandbox.read_file(_JUNIT_XML_PATH, start_line=1, end_line=100000)
            except (FileNotFoundError, KeyError):
                xml_text = ""

    f2p_passed, f2p_total, _ = score_nodeids(xml_text, task.fail_to_pass)
    p2p_passed, p2p_total, _ = score_nodeids(xml_text, task.pass_to_pass)
    regression_count = p2p_total - p2p_passed
    resolved = f2p_passed == f2p_total and p2p_passed == p2p_total and regression_count == 0

    log_text = (
        f"$ {test_cmd}\n"
        f"exit_code: {exec_res.exit_code}\n"
        f"timed_out: {exec_res.timed_out}\n"
        f"--- stdout ---\n{exec_res.stdout}\n"
        f"--- stderr ---\n{exec_res.stderr}\n"
    )
    patch_path, test_log_path = _write_artifacts(artifacts_dir, model_patch, log_text)

    return EvalOutcome(
        resolved=resolved,
        patch_applied=True,
        f2p_passed=f2p_passed,
        f2p_total=f2p_total,
        p2p_passed=p2p_passed,
        p2p_total=p2p_total,
        regression_count=regression_count,
        patch_path=patch_path,
        test_log_path=test_log_path,
    )
