/* MeetMind AI - charts.js
   Minimal dependency-free canvas charts (bar + line) for the dashboard.
   Intentionally simple - this is not a charting library, just enough to
   visualise real data from /api/analytics without adding a CDN dependency. */

const Charts = (() => {
  function themeColors() {
    const styles = getComputedStyle(document.documentElement);
    return {
      primary: styles.getPropertyValue("--primary").trim() || "#4f5eff",
      text: styles.getPropertyValue("--text-muted").trim() || "#667085",
      border: styles.getPropertyValue("--border").trim() || "#e3e7f1",
    };
  }

  function setupCanvas(canvas) {
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(rect.width, 100) * dpr;
    canvas.height = Math.max(rect.height, 100) * dpr;
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    return { ctx, width: rect.width, height: rect.height };
  }

  function barChart(canvas, data, { labelKey, valueKey, color } = {}) {
    if (!canvas || !data || !data.length) return;
    const { ctx, width, height } = setupCanvas(canvas);
    const colors = themeColors();
    ctx.clearRect(0, 0, width, height);
    const padding = { top: 12, right: 10, bottom: 26, left: 10 };
    const chartW = width - padding.left - padding.right;
    const chartH = height - padding.top - padding.bottom;
    const max = Math.max(...data.map((d) => d[valueKey]), 1);
    const barW = chartW / data.length;

    data.forEach((d, i) => {
      const val = d[valueKey];
      const barH = (val / max) * chartH;
      const x = padding.left + i * barW + barW * 0.18;
      const w = barW * 0.64;
      const y = padding.top + (chartH - barH);
      ctx.fillStyle = color || colors.primary;
      ctx.beginPath();
      const r = Math.min(4, w / 2);
      roundRect(ctx, x, y, w, barH || 1, r);
      ctx.fill();

      ctx.fillStyle = colors.text;
      ctx.font = "11px -apple-system, sans-serif";
      ctx.textAlign = "center";
      const label = String(d[labelKey]).slice(0, 10);
      ctx.fillText(label, x + w / 2, height - 8);
    });
  }

  function lineChart(canvas, data, { labelKey, valueKey } = {}) {
    if (!canvas || !data || !data.length) return;
    const { ctx, width, height } = setupCanvas(canvas);
    const colors = themeColors();
    ctx.clearRect(0, 0, width, height);
    const padding = { top: 12, right: 14, bottom: 24, left: 14 };
    const chartW = width - padding.left - padding.right;
    const chartH = height - padding.top - padding.bottom;
    const max = Math.max(...data.map((d) => d[valueKey]), 1);
    const stepX = data.length > 1 ? chartW / (data.length - 1) : 0;

    ctx.beginPath();
    ctx.strokeStyle = colors.primary;
    ctx.lineWidth = 2;
    data.forEach((d, i) => {
      const x = padding.left + i * stepX;
      const y = padding.top + (chartH - (d[valueKey] / max) * chartH);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    ctx.fillStyle = colors.primary;
    data.forEach((d, i) => {
      const x = padding.left + i * stepX;
      const y = padding.top + (chartH - (d[valueKey] / max) * chartH);
      ctx.beginPath();
      ctx.arc(x, y, 2.5, 0, Math.PI * 2);
      ctx.fill();
    });

    ctx.fillStyle = colors.text;
    ctx.font = "10.5px -apple-system, sans-serif";
    ctx.textAlign = "center";
    const step = Math.max(1, Math.ceil(data.length / 6));
    data.forEach((d, i) => {
      if (i % step !== 0 && i !== data.length - 1) return;
      const x = padding.left + i * stepX;
      ctx.fillText(String(d[labelKey]).slice(5), x, height - 6);
    });
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  return { barChart, lineChart };
})();
