"""真实 Chromium + FFmpeg 端到端 smoke test；仅供 CI/维护者显式运行。"""
import asyncio
import json
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from videoflow.code_animation import _render_async


SCENE = """<!doctype html>
<html><head><meta charset="utf-8"><style>
html,body{margin:0;width:100%;height:100%;background:#101827;color:white}
canvas{display:block;width:100%;height:100%}
</style></head><body><canvas id="stage" width="640" height="360"></canvas>
<script>
const canvas=document.getElementById("stage");
const ctx=canvas.getContext("2d");
window.render=(t)=>{
  ctx.fillStyle="#101827";ctx.fillRect(0,0,640,360);
  ctx.fillStyle="#60a5fa";ctx.beginPath();
  ctx.arc(80+t*80,180,34,0,Math.PI*2);ctx.fill();
  ctx.fillStyle="#ffffff";ctx.font="24px sans-serif";
  ctx.fillText("Code animation smoke test",24,48);
};
window.__ready=true;
</script></body></html>"""


def main():
    with tempfile.TemporaryDirectory(prefix="videoflow-code-animation-smoke-") as tmp:
        root = Path(tmp)
        scene = root / "scene.html"
        scene.write_text(SCENE, encoding="utf-8")
        spec = {
            "title": "CI code animation smoke test",
            "width": 640,
            "height": 360,
            "fps": 10,
            "duration": 1.0,
            "frames": 10,
            "scenes": [{"id": "SMOKE01", "html": scene, "duration": 1.0}],
            "output": root / "smoke.mp4",
        }
        report_dir = root / "report"
        report = asyncio.run(_render_async({}, spec, report_dir))
        output = root / "smoke.mp4"
        if not output.is_file() or output.stat().st_size < 1000:
            raise SystemExit("Smoke render did not produce a plausible MP4")
        if report["frames"] != 10 or report["resolution"] != "640x360":
            raise SystemExit(f"Unexpected smoke render report: {report}")
        report_file = report_dir / "render_report.json"
        if not report_file.is_file():
            raise SystemExit("Smoke render report was not written")
        print(json.dumps({
            "status": "passed",
            "output_bytes": output.stat().st_size,
            "report": report,
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
