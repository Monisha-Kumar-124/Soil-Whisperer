/* Soil Whisperer Chart.js dashboard & module visualizations */
(function () {
  "use strict";

  const COLORS = {
    forest: "#1b4332",
    leaf: "#2d6a4f",
    accent: "#40916c",
    mint: "#74c69d",
    earth: "#8d6346",
    blue: "#2b7ab9",
    amber: "#d49b27",
    palette: ["#1b4332", "#40916c", "#74c69d", "#8d6346", "#d4a373", "#2b7ab9", "#52b788"],
  };

  function showEmpty(canvasId, message) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    canvas.style.display = "none";
    const wrap = canvas.parentElement;
    if (wrap && !wrap.querySelector(".sw-chart-empty")) {
      const div = document.createElement("div");
      div.className = "sw-chart-empty";
      div.innerHTML = `<i class="fa-solid fa-chart-line fa-lg mb-2 opacity-50"></i><div>${message}</div>`;
      wrap.appendChild(div);
    }
  }

  function makeLineChart(canvasId, labels, values, label, color, unit) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    if (!labels || labels.length === 0) {
      showEmpty(canvasId, "No recorded measurements yet. Add a field record to populate this chart.");
      return;
    }
    new Chart(el, {
      type: "line",
      data: {
        labels: labels,
        datasets: [{
          label: label,
          data: values,
          borderColor: color,
          backgroundColor: color + "22",
          borderWidth: 2.5,
          tension: 0.35,
          fill: true,
          pointRadius: 3.5,
          pointHoverRadius: 5,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            beginAtZero: unit === "%",
            ticks: { callback: (v) => `${v}${unit || ""}` },
            grid: { color: "#e8eee9" },
          },
          x: { grid: { display: false } },
        },
      },
    });
  }

  function makeBarChart(canvasId, labels, values, label, color, unit) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    if (!labels || labels.length === 0) {
      showEmpty(canvasId, "No records yet. Run predictions or fetch weather to view trends.");
      return;
    }
    new Chart(el, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [{
          label: label,
          data: values,
          backgroundColor: color,
          borderRadius: 6,
          maxBarThickness: 38,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { callback: (v) => `${v}${unit || ""}` },
            grid: { color: "#e8eee9" },
          },
          x: { grid: { display: false } },
        },
      },
    });
  }

  function makeDoughnutChart(canvasId, labels, values) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return;
    if (!labels || labels.length === 0) {
      showEmpty(canvasId, "No crops registered or recommended yet.");
      return;
    }
    new Chart(el, {
      type: "doughnut",
      data: {
        labels: labels,
        datasets: [{
          data: values,
          backgroundColor: COLORS.palette,
          borderWidth: 2,
          borderColor: "#ffffff",
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "60%",
        plugins: { legend: { position: "bottom", labels: { boxWidth: 12, font: { size: 11 } } } },
      },
    });
  }

  const dashboardRoot = document.getElementById("swDashboardCharts");
  if (dashboardRoot) {
    const apiUrl = dashboardRoot.getAttribute("data-charts-url");
    fetch(apiUrl)
      .then((r) => r.json())
      .then((data) => {
        makeLineChart("chartMoisture", data.soil_moisture.labels, data.soil_moisture.values, "Soil Moisture", COLORS.blue, "%");
        makeLineChart("chartTemperature", data.temperature.labels, data.temperature.values, "Temperature", COLORS.amber, "°C");
        makeBarChart("chartRainfall", data.rainfall.labels, data.rainfall.values, "Rainfall", COLORS.accent, " mm");
        makeDoughnutChart("chartCrops", data.crop_distribution.labels, data.crop_distribution.values);
        makeBarChart("chartIrrigation", data.irrigation_history.labels, data.irrigation_history.values, data.irrigation_history.series_label, COLORS.forest, " mm");
        makeLineChart("chartPerformance", data.performance.labels, data.performance.values, "Soil Health Score", COLORS.leaf, "");
      })
      .catch(() => {
        ["chartMoisture", "chartTemperature", "chartRainfall", "chartCrops", "chartIrrigation", "chartPerformance"].forEach((id) => {
          showEmpty(id, "Unable to load chart data.");
        });
      });
  }

  // Soil Analysis nutrient bar chart
  const soilCanvas = document.getElementById("soilNutrientChart");
  if (soilCanvas && typeof Chart !== "undefined") {
    const labels = JSON.parse(soilCanvas.getAttribute("data-labels") || "[]");
    const values = JSON.parse(soilCanvas.getAttribute("data-values") || "[]");
    new Chart(soilCanvas, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [{
          label: "Parameter Score (0–100)",
          data: values,
          backgroundColor: values.map((v) => v >= 78 ? COLORS.accent : v >= 58 ? COLORS.amber : "#c44536"),
          borderRadius: 7,
          maxBarThickness: 44,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, max: 100 } },
      },
    });
  }
})();
