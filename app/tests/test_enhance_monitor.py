from ascv2.enhance import enhance, template_enhance
from ascv2.monitor import parse_time_report

MAC_TIME = """      612.34 real       400.10 user        20.50 sys
         17179869184  maximum resident set size
         18253611008  peak memory footprint
"""


def test_template_enhance_translates_camera_terms():
    out = template_enhance("la cámara se acerca lentamente mientras sonríe")
    assert out != ""
    assert "camera" in out.lower() or "dolly" in out.lower() or "zoom" in out.lower()


def test_enhance_template_backend():
    text, info = enhance("una ola rompe en la orilla", backend="template")
    assert text and info.get("backend") == "plantilla"


def test_parse_time_report_mac():
    r = parse_time_report(MAC_TIME)
    assert r["max_rss_bytes"] == 17179869184
    assert r["peak_footprint_bytes"] == 18253611008
    assert r["real_s"] == 612.34
