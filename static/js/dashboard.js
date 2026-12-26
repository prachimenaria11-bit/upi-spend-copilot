(() => {
  const el = document.getElementById("data");
  if (!el || !window.Chart) return;
  const payload = JSON.parse(el.textContent);
  const charts = [];

  const paletteColors = () => {
    const style = getComputedStyle(document.documentElement);
    return {
      ink: style.getPropertyValue("--ink").trim() || "#f4f7fc",
      gold: style.getPropertyValue("--gold").trim() || "#e2af52",
      acc: style.getPropertyValue("--acc").trim() || "#5ca5ff",
      grid: style.getPropertyValue("--line").trim() || "rgba(255,255,255,0.1)",
    };
  };

  const renderAll = () => {
    charts.forEach((c) => c.destroy());
    charts.length = 0;
    const c = paletteColors();
    const days = Array.from({ length: 31 }, (_, i) => String(i + 1).padStart(2, "0"));

    let run = 0, prevRun = 0;
    const currCum = days.map((d) => (run += payload.daily[d] || 0));
    const prevCum = days.map((d) => (prevRun += (payload.previous && payload.previous[d]) || 0));
    const lineCtx = document.getElementById("line");
    if (lineCtx) {
      charts.push(new Chart(lineCtx, {
        type: "line",
        data: {
          labels: days,
          datasets: [
            { label: "This month (₹)", data: currCum, borderColor: c.gold, backgroundColor: "rgba(226,175,82,0.18)", fill: true, tension: 0.35 },
            ...(Object.keys(payload.previous || {}).length
              ? [{ label: "Previous month (₹)", data: prevCum, borderColor: c.ink, borderDash: [5, 4], fill: false, tension: 0.35 }]
              : []),
          ],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { x: { grid: { color: c.grid }, ticks: { color: c.ink } }, y: { grid: { color: c.grid }, ticks: { color: c.ink } } }, plugins: { legend: { labels: { color: c.ink } } } },
      }));
    }

    const catCtx = document.getElementById("cat");
    const catLabels = Object.keys(payload.categories || {});
    const catValues = catLabels.map((k) => (payload.categories[k] || 0) / 100);
    if (catCtx) {
      charts.push(new Chart(catCtx, {
        type: "doughnut",
        data: {
          labels: catLabels,
          datasets: [{ data: catValues, backgroundColor: ["#e2af52", "#3e9b68", "#4d89cc", "#9c69c6", "#d6625a", "#7c8b9c"], borderWidth: 0 }],
        },
        options: { responsive: true, maintainAspectRatio: false, cutout: "60%", plugins: { legend: { position: "right", labels: { color: c.ink } } } },
      }));
    }

    const weekCtx = document.getElementById("week");
    if (weekCtx && payload.weekly) {
      const wLabels = Object.keys(payload.weekly);
      charts.push(new Chart(weekCtx, {
        type: "bar",
        data: { labels: wLabels, datasets: [{ label: "Weekly spend (₹)", data: wLabels.map((k) => payload.weekly[k]), backgroundColor: c.gold, borderRadius: 6 }] },
        options: { responsive: true, maintainAspectRatio: false, scales: { x: { grid: { display: false }, ticks: { color: c.ink } }, y: { grid: { color: c.grid }, ticks: { color: c.ink } } }, plugins: { legend: { display: false } } },
      }));
    }

    const dayCtx = document.getElementById("day");
    if (dayCtx) {
      charts.push(new Chart(dayCtx, {
        type: "bar",
        data: { labels: days, datasets: [{ label: "Daily spend (₹)", data: days.map((d) => payload.daily[d] || 0), backgroundColor: c.acc, borderRadius: 4 }] },
        options: { responsive: true, maintainAspectRatio: false, scales: { x: { grid: { display: false }, ticks: { color: c.ink } }, y: { grid: { color: c.grid }, ticks: { color: c.ink } } }, plugins: { legend: { display: false } } },
      }));
    }
  };

  renderAll();
  window.addEventListener("themechange", renderAll);
})();
