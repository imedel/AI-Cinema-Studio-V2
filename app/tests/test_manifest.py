from ascv2 import manifest


def test_manifest_integrity():
    ms = manifest.models()
    lic = manifest.licenses()
    for mid, m in ms.items():
        assert m["license"] in lic, mid
        for r in m.get("requires", []):
            assert r in ms, f"{mid} requiere {r} que no existe"
    for name, e in manifest.engines(include_dev=True).items():
        for mid in e.get("models", []):
            assert mid in ms, f"motor {name}: modelo {mid} desconocido"
        for preset, p in e.get("presets", {}).items():
            if name == "demo":
                continue
            assert p["width"] % e["res_multiple"] == 0, (name, preset)
            assert p["height"] % e["res_multiple"] == 0, (name, preset)
            step = 8 if e["frame_rule"] == "8k+1" else 4
            assert (p["frames"] - 1) % step == 0, (name, preset)


def test_packages_are_nested():
    b = set(manifest.package_models("basico"))
    r = set(manifest.package_models("recomendado"))
    c = set(manifest.package_models("completo"))
    assert b <= r <= c
    assert manifest.package_size_gb("basico") < manifest.package_size_gb("completo")


def test_requirements_expanded():
    out = manifest.expand_requirements(["ltx23-q4"])
    assert "gemma3-12b-4bit" in out


def test_engine_unavailable_without_models():
    assert not manifest.engine_available("wan5b")
    assert manifest.engine_available("demo")
