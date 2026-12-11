from ascv2.downloader import Progress, _match, git_blob_sha1


def test_match_include_exclude():
    assert _match("q4/model.safetensors", ["q4/*"], None)
    assert not _match("q8/model.safetensors", ["q4/*"], None)
    assert not _match("loras/a.safetensors", None, ["loras/*"])
    assert not _match("x/README.md", None, ["*.md"])


def test_git_blob_sha1(tmp_path):
    p = tmp_path / "f.txt"
    p.write_bytes(b"hello\n")
    # `git hash-object` de "hello\n"
    assert git_blob_sha1(p) == "ce013625030ba8dba906f756967f9e9ca394464a"


def test_progress_dict():
    p = Progress(model_id="m", total_bytes=100)
    p.done_bytes = 50
    d = p.as_dict()
    assert d["percent"] == 50
