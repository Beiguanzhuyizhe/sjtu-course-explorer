import { useEffect, useRef } from "react";

// A fixed, deterministic glyph atlas lets the surface move without the type flickering.
function paint(canvas: HTMLCanvasElement) {
  const ctx = canvas.getContext("2d", { alpha: false });
  if (!ctx) return;
  const g = ctx,
    letters = [..."·˙~+=*oж%、:;^/#∴彡水舟"];
  const atlas = document.createElement("canvas");
  atlas.width = letters.length * 32;
  atlas.height = 32;
  const ink = atlas.getContext("2d")!;
  ink.fillStyle = "#d5e5dc";
  ink.font = "22px Consolas,monospace";
  ink.textBaseline = "middle";
  letters.forEach((c, i) => ink.fillText(c, i * 32 + 2, 16));
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let frame = 0,
    last = 0,
    epoch = performance.now();
  const draw = (time: number) => {
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    const scale = Math.min(2, window.devicePixelRatio || 1);
    if (
      canvas.width !== Math.round(w * scale) ||
      canvas.height !== Math.round(h * scale)
    ) {
      canvas.width = Math.round(w * scale);
      canvas.height = Math.round(h * scale);
    }
    let seed = 1741;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.fillStyle = "#101417";
    g.fillRect(0, 0, canvas.width, canvas.height);
    const mobile = w < 760,
      sy = mobile ? Math.min(w / 970, h / 1320) : Math.min(w / 1270, h / 895);
    const sx = mobile ? sy : w / 1440;
    const originX = mobile ? w * 0.68 - 1085 * sx : 0,
      originY = mobile ? h * 0.98 - 872 * sy : h * 0.5 - 484 * sy;
    g.setTransform(
      scale * sx,
      0,
      0,
      scale * sy,
      scale * originX,
      scale * originY,
    );
    const bg = g.createRadialGradient(1070, 370, 10, 1070, 370, 600);
    bg.addColorStop(0, "#1c262b");
    bg.addColorStop(1, "#101417");
    g.fillStyle = bg;
    g.fillRect(0, -260, 1810, 1600);
    g.save();
    g.translate(1085, 375);
    g.scale(sy / sx, 1);
    g.fillStyle = "#ff6635";
    g.beginPath();
    g.arc(0, 0, 133, 0, Math.PI * 2);
    g.fill();
    g.strokeStyle = "rgba(10,15,19,.35)";
    g.lineWidth = 0.65;
    for (let y = -15; y <= 133; y += 4) {
      const dx = Math.sqrt(133 ** 2 - y ** 2);
      g.beginPath();
      g.moveTo(-dx, y);
      g.lineTo(dx, y);
      g.stroke();
    }
    g.restore();
    for (let k = 0; k < 140; k++) {
      const x = 620 + rnd() * 800,
        y = 115 + rnd() * 290;
      if (Math.hypot(x - 1085, y - 375) > 165) {
        g.fillStyle = "rgba(227,225,207," + rnd() * 0.6 + ")";
        g.fillRect(x, y, 1.2, 1.2);
      }
    }
    const width = mobile ? 1880 : 1470;
    for (let z = 0; z < 104; z++) {
      const depth = z / 103,
        dx = 5 + depth * 5,
        base = 429 + depth * 380;
      const points: number[][] = [];
      for (let x = -30; x < width; x += dx) {
        const u = x / 104 + depth * 6.4;
        const elev =
          Math.sin(u + time * 0.36) * 36 +
          Math.cos(x / 72 - depth * 10 - time * 0.27) * 22 +
          14 * Math.sin(x / 43 - depth * 2 + time * 0.39) +
          Math.sin(x / 175 - depth * 7 + time * 0.17) * 62;
        const peak =
          156 *
          Math.exp(
            -((x - (849 + depth * 235 + 18 * Math.sin(time * 0.22))) ** 2) /
              34000,
          ) *
          Math.cos(depth * 5.8 + time * 0.065) ** 4;
        const drop = 260 * Math.max(0, (770 - x) / 540);
        points.push([
          x,
          base +
            elev -
            peak +
            drop +
            Math.sin(x * 0.1 + z * 0.4 + time * 0.6) * 2,
          elev,
        ]);
      }
      g.globalAlpha = 1;
      g.beginPath();
      g.moveTo(-30, 1130);
      for (const [x, y] of points) g.lineTo(x, y);
      g.lineTo(width, 1130);
      g.closePath();
      g.fillStyle = "#101417";
      g.fill();
      for (const [x, y, elev] of points) {
        const light =
          Math.max(0.11, 0.55 - 0.0048 * elev) *
          (0.5 + 0.5 * Math.cos(depth * 29 + x / 170) ** 2);
        const opacity =
          (0.65 * light + 0.35 * rnd()) *
          Math.min(1, Math.max(0, (x - 435) / 375)) *
          Math.min(1, Math.max(0, (899 - y) / 160));
        const letter = Math.floor(rnd() * letters.length),
          offset = rnd() * 0.7;
        if (opacity <= 0) continue;
        g.globalAlpha = Math.min(1, opacity);
        const size = 12 + depth * 7;
        g.drawImage(
          atlas,
          letter * 32,
          0,
          32,
          32,
          x + offset,
          y - size * 0.62,
          size,
          size,
        );
      }
    }
    g.globalAlpha = 1;
  };
  const loop = (t: number) => {
    if (document.hidden || motion.matches) return;
    if (t - last > 1000 / 14) {
      draw((t - epoch) / 1000);
      last = t;
    }
    frame = requestAnimationFrame(loop);
  };
  const refresh = () => {
    cancelAnimationFrame(frame);
    epoch = performance.now();
    draw(0);
    if (!motion.matches && !document.hidden)
      frame = requestAnimationFrame(loop);
  };
  const resize = new ResizeObserver(refresh);
  resize.observe(canvas);
  motion.addEventListener("change", refresh);
  document.addEventListener("visibilitychange", refresh);
  refresh();
  return () => {
    resize.disconnect();
    cancelAnimationFrame(frame);
    document.removeEventListener("visibilitychange", refresh);
    motion.removeEventListener("change", refresh);
  };
}
export function Ocean() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (ref.current) return paint(ref.current);
  }, []);
  return <canvas ref={ref} className="water" aria-hidden="true" />;
}
