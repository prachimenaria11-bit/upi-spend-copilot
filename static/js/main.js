(() => {
  const root = document.documentElement;
  const palette = document.getElementById("palette");
  const themeBtn = document.getElementById("theme");

  const savedPalette = localStorage.getItem("copilot_palette") || "midnight";
  const savedDark = localStorage.getItem("copilot_dark") === "1";
  if (savedPalette === "warm") delete root.dataset.t;
  else root.dataset.t = savedPalette;
  if (savedDark) root.dataset.d = "1";

  if (palette) {
    palette.value = savedPalette;
    palette.addEventListener("change", () => {
      if (palette.value === "warm") delete root.dataset.t;
      else root.dataset.t = palette.value;
      localStorage.setItem("copilot_palette", palette.value);
      window.dispatchEvent(new CustomEvent("themechange"));
    });
  }
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      if (root.dataset.d) {
        delete root.dataset.d;
        localStorage.setItem("copilot_dark", "0");
      } else {
        root.dataset.d = "1";
        localStorage.setItem("copilot_dark", "1");
      }
      window.dispatchEvent(new CustomEvent("themechange"));
    });
  }

  if (window.lucide) window.lucide.createIcons();

  let gyroX = 0, gyroY = 0;
  document.querySelectorAll(".tilt-card, .hero .card").forEach((el) => {
    const tilt = (clientX, clientY) => {
      const rect = el.getBoundingClientRect();
      const px = (clientX - rect.left) / Math.max(rect.width, 1);
      const py = (clientY - rect.top) / Math.max(rect.height, 1);
      const rx = (0.5 - py) * 10;
      const ry = (px - 0.5) * 12;
      el.style.setProperty("--mx", `${(px * 100).toFixed(1)}%`);
      el.style.setProperty("--my", `${(py * 100).toFixed(1)}%`);
      el.style.transform = `perspective(900px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) translateY(-3px)`;
    };
    el.addEventListener("pointermove", (e) => tilt(e.clientX, e.clientY));
    el.addEventListener("pointerleave", () => { el.style.transform = ""; });
  });

  window.addEventListener("deviceorientation", (e) => {
    if (e.gamma !== null && e.beta !== null) {
      gyroX = Math.max(-25, Math.min(25, e.gamma)) * 0.03;
      gyroY = Math.max(-25, Math.min(25, e.beta - 45)) * 0.03;
    }
  });

  document.querySelectorAll(".count-up").forEach((el) => {
    const target = parseInt(el.dataset.value || el.textContent, 10);
    if (!Number.isFinite(target) || target <= 0) return;
    const start = performance.now();
    const step = (now) => {
      const t = Math.min((now - start) / 600, 1);
      el.textContent = Math.round(target * (1 - Math.pow(1 - t, 3))).toLocaleString("en-IN");
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });

  const canvas = document.getElementById("bg-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  let w = 0, h = 0, mx = 0, my = 0, angle = 0;

  const resize = () => {
    w = canvas.width = window.innerWidth;
    h = canvas.height = window.innerHeight;
  };
  resize();
  window.addEventListener("resize", resize);
  window.addEventListener("pointermove", (e) => {
    mx = (e.clientX / Math.max(w, 1) - 0.5) * 1.1;
    my = (e.clientY / Math.max(h, 1) - 0.5) * 1.1;
  });

  const cubeVerts = [
    [-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
    [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1],
  ];
  const cubeEdges = [
    [0, 1], [1, 2], [2, 3], [3, 0],
    [4, 5], [5, 6], [6, 7], [7, 4],
    [0, 4], [1, 5], [2, 6], [3, 7],
  ];

  const particles = Array.from({ length: 40 }, (_, i) => ({
    x: (Math.random() - 0.5) * 2.2,
    y: (Math.random() - 0.5) * 1.6,
    z: Math.random() * 2 + 0.5,
    s: Math.random() * 0.004 + 0.002,
    coin: i % 5 === 0,
  }));

  const project3D = (x, y, z, scale, cx, cy) => {
    const dist = 3.6 + z;
    const f = scale / Math.max(dist, 0.5);
    return [cx + x * f, cy + y * f, f];
  };

  const rotatePoint = ([x, y, z], ax, ay) => {
    const cx = Math.cos(ax), sx = Math.sin(ax);
    const cy = Math.cos(ay), sy = Math.sin(ay);
    const y1 = y * cx - z * sx;
    const z1 = y * sx + z * cx;
    const x2 = x * cy + z1 * sy;
    const z2 = -x * sy + z1 * cy;
    return [x2, y1, z2];
  };

  const frame = () => {
    if (!document.hidden) {
      ctx.clearRect(0, 0, w, h);
      angle += 0.008;
      const dark = root.dataset.d === "1" || root.dataset.t === "midnight";
      const gold = dark ? "226, 175, 82" : "23, 43, 69";
      const accent = dark ? "92, 165, 255" : "63, 99, 76";
      const cx = w * 0.5 - (mx + gyroX) * 60;
      const cy = h * 0.45 - (my + gyroY) * 45;
      const unit = Math.min(w, h) * 0.48;

      ctx.strokeStyle = `rgba(${accent}, ${dark ? 0.14 : 0.09})`;
      ctx.lineWidth = 1;
      for (let gx = -6; gx <= 6; gx++) {
        const [x1, y1] = project3D(gx * 0.7, 1.8, -1.5, unit, w * 0.5, h * 0.52);
        const [x2, y2] = project3D(gx * 0.7, 1.8, 3.5, unit, w * 0.5, h * 0.52);
        ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
      }
      for (let gz = -1; gz <= 6; gz++) {
        const zOff = gz * 0.7 - ((angle * 1.4) % 0.7);
        const [x1, y1] = project3D(-4.2, 1.8, zOff, unit, w * 0.5, h * 0.52);
        const [x2, y2] = project3D(4.2, 1.8, zOff, unit, w * 0.5, h * 0.52);
        ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
      }

      const ax = angle * 0.7 + my + gyroY;
      const ay = angle + mx + gyroX;
      const pts = cubeVerts.map((v) => project3D(...rotatePoint(v, ax, ay), unit * 1.05, cx, cy));
      ctx.strokeStyle = `rgba(${gold}, ${dark ? 0.32 : 0.2})`;
      ctx.lineWidth = 1.6;
      for (const [a, b] of cubeEdges) {
        ctx.beginPath();
        ctx.moveTo(pts[a][0], pts[a][1]);
        ctx.lineTo(pts[b][0], pts[b][1]);
        ctx.stroke();
      }

      for (const p of particles) {
        p.z -= p.s;
        if (p.z < 0.2) p.z = 2.6;
        const [sx, sy, f] = project3D(p.x * 2.2, p.y * 1.6, p.z, unit, cx, cy);
        const alpha = Math.min(0.65, (2.6 - p.z) * 0.35);
        ctx.fillStyle = `rgba(${gold}, ${alpha})`;
        if (p.coin) {
          ctx.font = `bold ${Math.max(12, Math.round(f * 0.14))}px Inter, sans-serif`;
          ctx.fillText("₹", sx, sy);
        } else {
          ctx.beginPath();
          ctx.arc(sx, sy, Math.max(1.5, f * 0.018), 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
})();
