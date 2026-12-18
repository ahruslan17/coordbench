"""Type-1 builds must stay byte-identical across the G/B -> 1/2 rename (E11).

The expected digests below were frozen from ``build_task.py`` at HEAD~ (the last revision with the
``G``/``B`` task types) for all 3 domains x L in {4, 8, 16, 24} x kappa in {low, mid, high} x seed 1.

Comparison rule: every file is compared by its relative path and raw bytes, except the two JSON files
that legitimately change with the rename.  ``hidden/task.json`` is compared with ``task_id`` normalised;
``meta.json`` is compared with ``task_id`` and the ``type`` field normalised (the spec requires the
integer ``1`` there while the frozen builds wrote ``"G"``).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from build_task import build  # noqa: E402

FROZEN = {
    'd1_rental/16/high': '396e19da30ffe11506b44751dab258a5b0578087af422d8b8b88e875f367375b',
    'd1_rental/16/low': 'ed55181909fd34df3235d60bb82a13aafa3b2bdffed55c5e388635b24f1ffcde',
    'd1_rental/16/mid': '7caefdbca88fa8114ba575d877a212a7aa41520e35a6432ef000071b02343a49',
    'd1_rental/24/high': '67e1743bd760c7022d6270de341ad1ee5487bba7950f2f0c02f948e0ba50c341',
    'd1_rental/24/low': 'f119b5f40cbb2b31eff2b43c206930dbf34c521350af48bd6480364b05bb36ab',
    'd1_rental/24/mid': '2acac53d746eda936dcfef88b450212c5c4dd02c04046a6b25e50f80d9b15ca3',
    'd1_rental/4/high': '6b6ddce7588b321a8f70116e45a99d048e5362b847abcc77ae7055ae509f3c99',
    'd1_rental/4/low': '7f059a6e598d952bb4f2e0b39d9b3894ca6f089abb0f5576d1c364ff534c70bc',
    'd1_rental/4/mid': '5d1f60364c7a10a3aaceb35e0fa03a5ccffe99af94842039177c36a079b8862b',
    'd1_rental/8/high': 'e4c075fe5eb56ee76bfd8011c4596de36b81fe1817c9dd6e5ac4e38172789b5c',
    'd1_rental/8/low': '0a38b85886dd814f8906cff3eccdfa4817031aac2983de6b0e0ef011877672ae',
    'd1_rental/8/mid': '6031c44d4ea30700195ddbd24794a43329177daf312ccade5f91f95bdca0deda',
    'd2_interpreter/16/high': '51b7c4113681cb3e6fa6eade6bd59ca52cc2bd5a0aa8059af304e982e8307f74',
    'd2_interpreter/16/low': 'f4b6e91d35c516b8143eae46c6b996df5d90bf0d569b73a768f49185846b575e',
    'd2_interpreter/16/mid': '24e61c61647d973737afd597a6f83cb940118654c99bc61aad55a4fe49e8be01',
    'd2_interpreter/24/high': '2febf19b87d8901fb9c4bf41f3a362bc0e02bfcb45338b8d51aaa46d27fb292d',
    'd2_interpreter/24/low': '529757af3279b14cfbb75e8e7724082a5020fb523aa72bf32d1d67177459a29d',
    'd2_interpreter/24/mid': '338a54b8b9d4ae6baeb9a843f02e0481d3d20753f5e759f621bb8a3eb96ae98a',
    'd2_interpreter/4/high': 'da9f2670506da45d3f9224275366885c9e60e5d53c8262f87b6e7401dc87383b',
    'd2_interpreter/4/low': 'e6f55b3dccd8f6c11f0604c4cac052b266628edb6121d465df6c95388d63b7d8',
    'd2_interpreter/4/mid': '51bff51839712a82c033ed87674088ca45135559ac29f2c715098bb1ce4c6833',
    'd2_interpreter/8/high': '072771d27f18ac65adc8f29fcf63f4fa7ea58cded160069dfd71ab57ae7726cc',
    'd2_interpreter/8/low': '3e4cbac5e421a0724df8de30da879e0463b16a767288ca5b1db6d34c6a31baba',
    'd2_interpreter/8/mid': 'b043c6c23b3e317898b1441e9f71f8317a7c8fb2554ffe6fd3625222878f7622',
    'd3_etl/16/high': '8e760d116be207f2d41cc8165d3866ab4e6649cf90857e2b88ae2fe8f588b1b9',
    'd3_etl/16/low': 'c1386eaf2e393f079c5b537c85fb436cb0b176617855ace46f86fb9b6c0fa968',
    'd3_etl/16/mid': '81f1d83997d6f81e6c4e6b50a115cbcc8db45df2908f3dbd1d2abe481f2f5b4c',
    'd3_etl/24/high': '34f5f1154a9310d203a16178c910e22009bc1fbb44504043a1ab4378584b93c0',
    'd3_etl/24/low': '17aa96789d5a0a3e1a038ffc022bef7438b7058ba12bbff0b51e3a67a06e0804',
    'd3_etl/24/mid': '4cfe17e8ad38b6f683c1e34b4022032ef2c6705bc26da537161aba8abebb00cd',
    'd3_etl/4/high': '1b0636f916349a812417600a60825170bce19a9214d53d8ebd5d8d3d3ed7b8f1',
    'd3_etl/4/low': '70b5a82d6e9e67fcdc5ac43f3c54463387bb421aed488cc4ea25a20f6bd93053',
    'd3_etl/4/mid': '8e9b235806dd248ae3b533db599fb1d66185dd481a77aafdf01174d289c8ed6f',
    'd3_etl/8/high': 'e541777275855d1d0e91dda5cf42e9243480717006c3a4684f5967ad0c83f51d',
    'd3_etl/8/low': 'f7ccbbe6b8b9ab2f77cfe7591653d4f1f16c915e5ded482b017c85ad7fdced0a',
    'd3_etl/8/mid': '9f25ecd8fdabc0d7cf973712a148189aedd287e3cacafbd8408b2c61b7cba5c6',
}


def digest(task_dir: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(task_dir.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(task_dir).as_posix()
        data = path.read_bytes()
        if rel == "meta.json":
            obj = json.loads(data)
            obj["task_id"] = "<TASK_ID>"
            obj["type"] = "<TYPE>"
            data = json.dumps(obj, sort_keys=True, indent=1).encode()
        elif rel == "hidden/task.json":
            obj = json.loads(data)
            obj["task_id"] = "<TASK_ID>"
            data = json.dumps(obj, sort_keys=True, indent=1).encode()
        h.update(rel.encode())
        h.update(b"\0")
        h.update(data)
        h.update(b"\0")
    return h.hexdigest()


@pytest.mark.parametrize("config", sorted(FROZEN))
def test_type1_build_unchanged(config, tmp_path):
    domain, L, kappa = config.split("/")
    d = build(domain, int(L), kappa, 1, 1, tmp_path)
    assert d.name == f"{domain}-L{L}-{kappa}-T1-s1"
    meta = json.loads((d / "meta.json").read_text())
    assert meta["type"] == 1
    assert digest(d) == FROZEN[config]
