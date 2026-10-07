# -*- coding: utf-8 -*-
"""published/current.json 条件发布指针 单元测试(七步令第③步验收)。

三件:
  1. 条件写首写: 空桶 If-None-Match:* 创建成功,内容与 get 回读一致;
  2. 冲突拒改: 已有指针再 create(If-None-Match:*)/旧 ETag update(If-Match) 一律冲突,
     线上指针字节不变(不静默覆盖);
  3. get 回读 + If-Match 正确 ETag 更新成功。

FakeS3 精确复刻 S3 条件写语义(PreconditionFailed),不连真实 AWS。
跑法: 仓库根 && Python312 -m pytest tests/test_pointer.py -q
"""
from __future__ import annotations

import hashlib
import json
import sys
import types
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "publish"))
import pointer as ptr  # noqa: E402

BUCKET = "site-bucket"
KEY = ptr.POINTER_KEY


class FakeS3:
    """最小 S3: put_object(IfNoneMatch/IfMatch 条件写)+ get_object。ETag=内容 md5。"""

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.etags: dict[str, str] = {}
        self.exceptions = types.SimpleNamespace(ClientError=ClientError)

    @staticmethod
    def _err(code: str):
        return ClientError({"Error": {"Code": code, "Message": code}}, "PutObject")

    def put_object(self, Bucket, Key, Body, **kw):
        etag = '"' + hashlib.md5(bytes(Body)).hexdigest() + '"'
        if "IfNoneMatch" in kw:
            if kw["IfNoneMatch"] == "*" and Key in self.objects:
                raise self._err("PreconditionFailed")
        if "IfMatch" in kw and self.etags.get(Key) != kw["IfMatch"]:
            raise self._err("PreconditionFailed")
        self.objects[Key] = bytes(Body)
        self.etags[Key] = etag
        return {"ETag": etag}

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "NoSuchKey"}}, "GetObject")
        return {"ETag": self.etags[Key], "Body": types.SimpleNamespace(read=lambda: self.objects[Key])}


def _body(revision="r0001", run_id="ep_houdal_0201"):
    return ptr.pointer_body(
        run_id=run_id, revision=revision,
        artifact_prefix=f"awsbatch/runs/{run_id}/{revision}",
        manifest_sha256="a" * 64,
    )


# --------------------------------------------------------------- 1. 条件写首写
def test_create_first_write_succeeds_and_reads_back():
    s3 = FakeS3()
    body = _body()
    etag = ptr.put_pointer(s3, BUCKET, KEY, body, if_none_match="*")
    assert etag == s3.etags[KEY].strip('"')
    assert s3.objects[KEY] == body

    got_body, got_etag = ptr.get_pointer(s3, BUCKET)
    assert got_body == body
    assert got_etag == etag
    doc = json.loads(got_body)
    assert doc["schema"] == "published_pointer/v1"
    assert doc["run_id"] == "ep_houdal_0201"
    assert doc["revision"] == "r0001"
    assert doc["manifest_sha256"] == "a" * 64
    assert doc["published_time"]


# --------------------------------------------------------------- 2. 冲突拒改
def test_conflict_rejects_silent_overwrite():
    s3 = FakeS3()
    first = _body(revision="r0001")
    ptr.put_pointer(s3, BUCKET, KEY, first, if_none_match="*")

    # create 重复首写 → 冲突
    with pytest.raises(ptr.PointerConflict) as ei:
        ptr.put_pointer(s3, BUCKET, KEY, _body(revision="r0002"), if_none_match="*")
    assert ei.value.live_etag == s3.etags[KEY].strip('"')
    assert ei.value.live_body == first

    # 旧 ETag 的 If-Match 更新 → 冲突
    stale = '"' + hashlib.md5(b"stale").hexdigest() + '"'
    with pytest.raises(ptr.PointerConflict):
        ptr.put_pointer(s3, BUCKET, KEY, _body(revision="r0003"), if_match=stale)

    # 线上指针字节不变(未静默覆盖)
    got_body, got_etag = ptr.get_pointer(s3, BUCKET)
    assert got_body == first
    assert json.loads(got_body)["revision"] == "r0001"
    assert got_etag == s3.etags[KEY].strip('"')


# --------------------------------------------------------------- 3. get 回读 + If-Match 更新
def test_get_and_conditional_update_with_expected_etag():
    s3 = FakeS3()
    ptr.put_pointer(s3, BUCKET, KEY, _body(revision="r0001"), if_none_match="*")
    body, etag = ptr.get_pointer(s3, BUCKET)
    assert json.loads(body)["revision"] == "r0001"

    nxt = _body(revision="r0002")
    new_etag = ptr.put_pointer(s3, BUCKET, KEY, nxt, if_match=etag)
    assert new_etag != etag
    got_body, got_etag = ptr.get_pointer(s3, BUCKET)
    assert json.loads(got_body)["revision"] == "r0002"
    assert got_etag == new_etag

    # 无指针时 get 报缺失
    with pytest.raises(ptr.PointerMissing):
        ptr.get_pointer(FakeS3(), BUCKET)


# --------------------------------------------------------------- 附加: assemble ClaimGate 对真实产物核验
@pytest.mark.skipif(
    not (ROOT / "artifacts" / "gold" / "episode_houdal_0201").is_dir(),
    reason="generated episode RunBundle artifacts are not present in this checkout",
)
def test_assemble_claim_gate_pass_on_gold_episode():
    import assemble  # publish/assemble.py

    bundle = assemble.load_bundle()
    assert set(bundle) == set(assemble.BUNDLE_SOURCES)
    release_body, gate = assemble.build_release("ep_houdal_0201", "r0001", assemble.DEFAULT_PREFIX, bundle)
    assert gate["state"] == "PASS", gate["checks"]
    assert gate["claim_count"] == 11
    assert gate["active_claims"] == 11
    rel = json.loads(release_body)
    assert rel["manifest_sha256"] == bundle["manifest.json"][1]
    assert {o["name"] for o in rel["objects"]} == set(assemble.BUNDLE_SOURCES)
