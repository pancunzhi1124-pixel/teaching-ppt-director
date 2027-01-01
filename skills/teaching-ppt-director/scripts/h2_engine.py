"""Offline Harness² comparison. Only snapshot IDs and JSON observations enter the run."""

import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace


def run(probe, compose) -> str:
    """Compare base/A/B and repeat the chosen snapshot on the final rollout."""
    from harness2.core.proposer import Reply
    from harness2.core.recursion import run_parallel
    from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec, RunView
    from harness2.substrate import CODEX_SURFACE

    candidates = {"inv1": "A", "dom1": "B"}
    choices = ("base", "A", "B", "merged")
    # One editable ID only. Nested README stubs have platform-specific separators.
    surface = replace(CODEX_SURFACE, stubs=())
    unused = ChannelSpec("opencode", "")

    def observe(name):
        data = probe(name)
        if not isinstance(data, dict):
            raise TypeError("A snapshot must return an observation dictionary")
        return json.dumps(data, sort_keys=True, allow_nan=False)

    class Adapter:
        substrate = SimpleNamespace(name="offline", surface=lambda: surface)
        selected = None

        def task_prompt(self, task_id):
            return "Check the teaching material against the same requirements."

        def validate_tree(self, tree):
            if set(tree) != {"AGENTS.md"} or tree["AGENTS.md"] not in choices:
                raise ValueError("Unexpected snapshot ID or file")

        def execute(self, task_id, harness_dir, run_id):
            name = "base" if harness_dir is None else (harness_dir / "AGENTS.md").read_text(encoding="utf-8")
            if name != {**candidates, "base": "base", "agg1": self.selected}[run_id]:
                raise RuntimeError("Unexpected snapshot substitution")
            body = observe(name)
            if run_id == "agg1" and body != self.expected:
                raise RuntimeError("Snapshot observations changed on the final rollout")
            folder = self.spec.runs_root / run_id
            folder.mkdir(parents=True)
            (folder / "checks.json").write_text(body, encoding="utf-8")
            return folder

        def delivered(self, run_dir):
            return (run_dir / "checks.json").is_file()

        def deliverable_text(self, run_dir):
            return (run_dir / "checks.json").read_text(encoding="utf-8")

        def trajectory(self, run_dir, *, obs_trunc):
            return "[ACTION] Inspect snapshot\n[OBSERVATION]\n" + self.deliverable_text(run_dir)

        def call(self, mission, context_dir, label, **kwargs):
            # Scripted proposals. Use only the evidence assembled by run_parallel.
            stage = label.split(".")[0]
            if stage == "agg1":
                paths = {"base": context_dir / "deliverables/base.md"}
                for key, name in candidates.items():
                    paths[name] = context_dir / "pool" / key / "produced.md"
                    if not paths[name].is_file():
                        raise RuntimeError(f"Missing observations for candidate {name}")
                raw = {key: path.read_text(encoding="utf-8") for key, path in paths.items()}
                name = compose({key: json.loads(body) for key, body in raw.items()})
                if name not in choices:
                    raise ValueError("Unknown snapshot selected")
                self.selected = name
                self.expected = observe(name) if name == "merged" else raw[name]
            else:
                name = candidates[stage]
            workspace = context_dir / "harness"
            (workspace / "AGENTS.md").write_text(name, encoding="utf-8")
            return Reply(label, name, ok=True, workspace=workspace)

    with TemporaryDirectory(prefix="h2-check-") as temp:
        root = Path(temp)
        adapter = Adapter()
        adapter.spec = BenchSpec(
            name="offline", runs_root=root / "runs", install_mode="codex_root",
            prompts=BenchPrompts(work=adapter.task_prompt("check")),
            channels={"proposer": unused, "selector": unused},
        )
        base = adapter.execute("check", None, "base")
        result = run_parallel(
            "check", k=1, base=[RunView("base", "base", base, True, adapter.delivered(base))],
            adapter=adapter, prop=adapter, work_dir=root, run_id_of=str,
            base_tree={"AGENTS.md": "base"}, propose_workers=2, rollout_workers=2,
        )
        for view in result.rollouts.values():
            if not view.ok or not view.delivered:
                raise RuntimeError(f"{view.label} failed: {view.error}")
        if (not result.ok or result.fell_back or adapter.selected is None
                or set(result.rollouts) != {"base", "inv1", "dom1", "agg1"}):
            raise RuntimeError("Harness² could not complete all comparison stages")
        return adapter.selected
